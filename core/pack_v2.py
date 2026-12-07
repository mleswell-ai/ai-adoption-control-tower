"""
Steering pack v2 (T37) - rendering and checks only.

Pure functions: no model call, no Decision Log write, no approval write. The
caller (core/pack_run.py) builds a `ctx` dictionary; render(ctx) writes the
whole page in code, and check_pack(text, ctx) runs every deterministic check.

Reuses the unchanged v1 helpers in core/pack.py (the base run, the figure
provenance rule, the confidence lines, the sources line, the checkable-figure
finder), so the A5 card and decide step work on the v2 text unchanged.

Model-written text on the page is bounded in code (amended after gate 2): the steer
is one checked sentence; each Investigator statement is cut at a fixed number of words
with a visible marker; a statement already shown as the Top finding is not repeated in
the disagreement table; and render() tightens those cuts in fixed steps (LEVELS) when
the page would pass MAX_WORDS_V2. The same cut applies to every side: no step prefers
one side. Facts are shown as their value without the run-local fact id, and the two
evidence lines name the measure, group and period from the fact ledger.

The page never carries: research citations, a triage mismatch section, a
vendor terms check, the word "worked", or a pass badge. Licence cost and
hours are shown side by side and are never netted: no code path here divides
or subtracts them.

Standard-library Python only.
"""

import csv
import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from core import investigation, pack

MAX_WORDS_V2 = 1100            # judgement call: one printed page with three tables (O6)
TIER_OF = {"A2": 1, "A8": 1, "A1": 2, "A3": 2, "A4": 2, "A5": 3, "A6": 3, "A7": 3}
TIER_NAMES = {1: "Sets the rules or accepts a high risk",
              2: "Commits the firm to act",
              3: "Confirms a record or a report"}
NOT_AVAILABLE = pack.NOT_AVAILABLE
DISAGREE = "Investigators disagree"
FIGURES_DISAGREE = "Figures disagree - check before deciding"
NO_PLAN = "No plan this week"
SECTION_9 = "Investigators disagree, and Not available this week"
NEVER_NETTED = "Licence cost and hours are shown side by side and are never netted into a cash figure."
INSUFFICIENT_CAVEAT = ("Insufficient data: the data this question depends on has not arrived. "
                       "Anything below rests on other data and must not be acted on until it has.")
LABELS_PLANTED = "Text themes use planted development stand-in labels, not a model labelling run."
LABELS_MISSING = "Text labels: " + NOT_AVAILABLE + "."

WORKED_RX = re.compile(r"\bworked\b", re.I)
BADGE_RX = re.compile(r"review passed|passed review|reviewed and passed|reviewer: pass|verdict: pass|"
                      r"quality assured|checked by the reviewer", re.I)
CITATION_RX = re.compile(r"\bet al\.|arxiv|\(\s*(19|20)\d\d\s*\)", re.I)
EXCLUDED_RX = re.compile(r"triage mismatch|vendor terms", re.I)
# "Tier 1" is a label written by code, not a figure. Only this exact token is exempt.
TIER_LABEL_RX = re.compile(r"\bTier [123]\b")
TIER_CODE_RX = re.compile(r"\bA[1-8]\b")
FACT_RX = investigation.FACT_RX
WORD_RX = re.compile(r"[A-Za-z0-9][A-Za-z0-9'%.,\-]*")      # the same rule as pack._words
CUT_MARK = " ... [cut, see run report]"
SEE_TOP = "See Top finding."
SIDES_LEFT_OUT = "The statements are left out here for space; each is in its run's report."
WITHHELD = "Text withheld by a wording rule; see the run report."
PLAN_REASON_WITHHELD = "the plan stage did not finish; the reason is in the pack record"
PLAN_REASON_WORDS = 40
MORE_DISAGREEMENTS = "More disagreements than fit here were found; all of them are in the pack record."
EVIDENCE_WORDS = 30            # one evidence line (ledger text, not model text); never reached on week 26
# Word limits for model-written text, loosest first (judgement call, gate 2). render() uses the
# first level whose page is within MAX_WORDS_V2. statement: the Top finding statement or the
# no-finding reason; settle: what would settle it; side: one statement in the disagreement
# table (0 = the Statement column is left out); rows: side rows shown in that table.
LEVELS = ({"statement": 80, "settle": 40, "side": 80, "rows": 6},
          {"statement": 40, "settle": 25, "side": 30, "rows": 4},
          {"statement": 25, "settle": 15, "side": 0, "rows": 4},
          {"statement": 20, "settle": 12, "side": 0, "rows": 2})
VALUE_ONLY_UNITS = ("band", "date or text", "number", "")

HEADINGS = ("## Headline", "## Decisions needed this week", "## Top finding", "## Adoption",
            "## Value", "## Risks and overdue conditions", "## Follow-up check",
            "## Proposed intervention", "## " + SECTION_9, "## How sure are we", "## Sources")


def _canon(obj):
    return pack._canon(obj)


def _dec(x):
    try:
        return Decimal(str(x).replace(",", "")).normalize()
    except InvalidOperation:
        return None


def _quarter(as_of):
    if isinstance(as_of, str):
        as_of = date.fromisoformat(as_of[:10])
    return f"{as_of.year}-Q{(as_of.month - 1) // 3 + 1}"


# ---------------------------------------------------------------------------
# Licence lines
# ---------------------------------------------------------------------------

def licence_lines(data_root, as_of):
    """One row per function for the quarter holding as_of. verified_net_hours is summed in
    code per function from value_risk's verified entries (each carries its function); if
    that report cannot be built, the value is None and the firm total is shown once."""
    quarter = _quarter(as_of)
    out = {"quarter": quarter, "label": "synthetic", "rows": [], "firm_total_net_hours": None}
    by_function, total = {}, None
    try:
        from core import value_risk
        b = value_risk.build_report(Path(data_root), check=False)["benefits"]
        total = b["verified_total"]["net_hours"]
        if all(e.get("function") for e in b["verified_by_use_case"]):
            for e in b["verified_by_use_case"]:
                by_function[e["function"]] = by_function.get(e["function"], 0) + e["net_hours"]
        else:
            by_function = None
    except Exception:                                  # report, never guess
        by_function = None
    out["firm_total_net_hours"] = total
    path = Path(data_root) / "data_v2" / "licence_costs.csv"
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = [r for r in csv.DictReader(f) if r.get("quarter") == quarter]
    except OSError:
        rows = []
    for r in rows:
        out["rows"].append({
            "function": r["function"], "licences": int(r["licences"]),
            "quarter_cost_gbp": r["quarter_cost_gbp"],
            "verified_net_hours": None if by_function is None else by_function.get(r["function"], 0),
            "capacity_redeployed_to": r["capacity_redeployed_to"]})
    return out


# ---------------------------------------------------------------------------
# Decisions with tiers
# ---------------------------------------------------------------------------

def _tier(item):
    for field in ("decision", "who", "options"):
        m = TIER_CODE_RX.search(item.get(field, ""))
        if m:
            return TIER_OF[m.group()]
    return 3                    # no approval code found: treated as confirming a record


def decisions_v2(base_run, project_dir):
    d = pack.decisions(base_run, project_dir)
    needed = [dict(i, tier=_tier(i)) for i in d["needed"]][:pack.MAX_DECISIONS]
    by_tier = {1: [], 2: [], 3: []}
    for i in d["also_pending"]:
        i = dict(i, tier=_tier(i))
        by_tier[i["tier"]].append(i)
    return {"needed": needed, "also_pending_by_tier": by_tier, "plan": d["plan"]}


def _also_pending(dec):
    by = dec.get("also_pending_by_tier") or {}
    out = []
    for t in (1, 2, 3):
        out += by.get(t) or by.get(str(t)) or []
    return out


# ---------------------------------------------------------------------------
# Steer
# ---------------------------------------------------------------------------

def wording_problems(text):
    out = []
    if WORKED_RX.search(text or ""):
        out.append("contains the word 'worked'; use 'moved' or 'did not move'")
    m = BADGE_RX.search(text or "")
    if m:
        out.append(f"contains a pass badge ('{m.group()}')")
    m = CITATION_RX.search(text or "")
    if m:
        out.append(f"contains a research citation ('{m.group()}')")
    m = EXCLUDED_RX.search(text or "")
    if m:
        out.append(f"contains '{m.group()}', which is not part of this pack")
    return out


def check_steer(steer, base_run):
    narr = {"Run": base_run["run_id"], "Steer": steer, "Intervention summary": ""}
    problems = [p for p in pack.check_narrative(narr, base_run)
                if p != "no 'Intervention summary:' line"]
    return problems + wording_problems(steer)


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def _v1_sections(base_run):
    """The v1 text for the code-built sections, so the line formats stay identical."""
    text = pack.render(base_run, {"Run": "", "Steer": "", "Intervention summary": ""},
                       {"needed": [], "also_pending": []}, "")
    out = {}
    for part in re.split(r"^## ", text, flags=re.M)[1:]:
        head, _, body = part.partition("\n")
        out[head.strip()] = [l for l in body.rstrip("\n").split("\n")]
    for k, lines in out.items():
        while lines and not lines[-1].strip():
            lines.pop()
    return out


def _outcomes(ctx):
    return {o["slot"]: o for o in ctx.get("outcomes") or []}


def _facts_of(outcome):
    return {f["id"]: f for f in (outcome or {}).get("facts") or []}


def _unit_words(unit):
    """The first word of a unit ("points" in "points on a 1 to 5 scale"), with a plural s
    removed, for the doubled-unit check."""
    return {w.lower().rstrip("s") for w in re.findall(r"[A-Za-z]+", str(unit))[:1]}


def _fact_value(fact, before="", after=""):
    """A fact's value as the page shows it: no fact id, and no unit when the text around it
    already names that unit ("rank {F48}", "{F42} points", "week {F14}"). Only the unit word
    is ever left out; the value is always the ledger's."""
    unit, value = str(fact.get("unit", "")), fact.get("value")
    if unit == "%":
        return f"{value}%"
    if unit in VALUE_ONLY_UNITS:
        return str(value)
    # "near" is the three words before the fact in the same clause ("claimed hours of {F4}")
    # and the word straight after it ("{F42} points").
    clause = re.split(r"[.;:(]", before)[-1]
    a = re.match(r"\s*([A-Za-z]+)", after)
    near = {w.lower().rstrip("s") for w in re.findall(r"[A-Za-z]+", clause)[-3:] + ([a.group(1)] if a else [])}
    if near & _unit_words(unit):
        return str(value)
    if unit == "week number":
        return f"week {value}"
    return f"{value} {unit}"


def _ins(text, facts):
    """Model text with each cited fact's value inserted by code. The text may hold {F12}
    placeholders or the join's inserted form ("34.0% [F12]"); both give the same result."""
    text = text or ""
    for f in facts.values():
        text = text.replace(investigation._show(f), "{" + str(f["id"]) + "}")
    return FACT_RX.sub(lambda m: _fact_value(facts[m.group(1)], text[:m.start()], text[m.end():])
                       if m.group(1) in facts else m.group(0), text)


def _cut(text, limit):
    """Text cut after `limit` words (counted as pack._words counts them), with a visible marker."""
    words = list(WORD_RX.finditer(text))
    if len(words) <= limit:
        return text
    return text[:words[limit - 1].end()].rstrip(" ,;:(") + CUT_MARK


def _model_text(text, facts, limit):
    """Investigator text as the page shows it: one line, fact values inserted by code, an em or
    en dash written as a spaced hyphen, no table bar or heading mark, cut at `limit` words.
    Text that would break a wording rule of the page ("worked", a pass badge, a citation, an
    excluded section name) is withheld and the page says so, so one sentence from one run
    cannot block the whole pack; check_pack still applies every wording rule to the finished
    page."""
    text = _one_line(_ins(text, facts))
    for dash in pack.DASHES:
        text = text.replace(dash, " - ")
    text = " ".join(text.replace("#", " ").split())      # no "## Sources" inside a sentence
    if wording_problems(text):
        return WITHHELD
    return _cut(text, limit)


def _evidence_fact(item, facts):
    """The ledger fact behind a cited item (a fact dict or a fact id), or None."""
    fid = item.get("id") if isinstance(item, dict) else item
    return facts.get(fid) if isinstance(fid, str) else None


def _shown(item, facts):
    """A cited fact as the page shows it: what was measured, for which group and period, and
    the value. A fact dict, a fact id, or text already shown."""
    if item is None or item == "":
        return None
    fact = item if isinstance(item, dict) else _evidence_fact(item, facts)
    if fact is None:
        return _one_line(item)
    return _cut(_one_line(f"{fact.get('measure', '')}, {fact.get('group', '')}, {fact.get('period', '')} = "
                          f"{_fact_value(fact)}"), EVIDENCE_WORDS)


def _one_line(text):
    return " ".join(str(text).replace("|", "/").split())


def _slot_label(o):
    vals = " ".join(str(v) for v in (o.get("slots") or {}).values())
    return f"{o.get('menu_id', '')} {vals}".strip()


def _val(v):
    unit = v.get("unit", "")
    if unit == "%":
        return f"{v['value']}%"
    return str(v["value"]) if unit in ("band", "date or text", "") else f"{v['value']} {unit}"


def _needs_section_9(ctx):
    j = ctx.get("join") or {}
    return bool(j.get("figure_conflicts") or j.get("interpretation_conflicts") or j.get("not_available"))


def _top_finding_lines(ctx, lim):
    base = ctx["base_run"]
    j = ctx.get("join") or {}
    tf = j.get("top_finding")
    if not base["sections"].get("top_issue"):
        return ["No function is Stalling or on Watch, so no top investigation ran."]
    if not tf:
        return [f"{NOT_AVAILABLE} (no investigation result)"]
    if "statement" not in tf and "no_finding_reason" in tf:
        facts = _facts_of(_outcomes(ctx).get(tf.get("slot")))
        reason = _model_text(tf.get("no_finding_reason") or "", facts, lim["statement"])
        return ["No supported explanation was found" + (f": {reason}" if reason else ".")]
    if "statement" not in tf:
        return [f"{NOT_AVAILABLE} ({tf.get('status', 'no result')})"]
    o = _outcomes(ctx).get(tf.get("slot"))
    facts = _facts_of(o)
    against = _shown(tf.get("evidence_against"), facts)
    out = []
    if tf.get("status") == "insufficient_data":
        out += [f"**{INSUFFICIENT_CAVEAT}**", ""]
    run = f" Run {tf['run_id']}." if tf.get("run_id") else ""
    out += [f"Factor: {tf['factor']}; about: {tf['about']}; support: {tf['support']}.{run}",
            "Possible explanation (not a cause): " + _model_text(tf["statement"], facts, lim["statement"]),
            "Strongest evidence for: " + (_shown(tf.get("evidence_for"), facts) or "none found"),
            "Strongest evidence against: " + (against or "none found"),
            "What would settle it: " + _model_text(tf.get("would_settle", ""), facts, lim["settle"])]
    return out


def _plan_lines(ctx, v1):
    base = ctx["base_run"]
    ch = base["sections"].get("change", {})
    v1_lines = v1.get("Proposed intervention", [])
    pr = ctx.get("plan_result") or {"status": "not_run", "reason": "the plan stage did not run"}
    if ch.get("status") == "ok" and (ch.get("data") or {}).get("function"):
        out = [v1_lines[0]] if v1_lines else []
        status = pr.get("status")
        if status in ("passed", "review_failed"):
            out.append(f"Plan: {pr.get('plan_id', '')} submitted for A3 ({pr.get('approval_id', '')}); "
                       "status Pending. Messages stay Draft until A4.")
        elif status == "check_failed":
            out.append(f"{NO_PLAN} - the draft plan failed its checks and was not submitted.")
        elif status == "no_plan":
            reason = (ch["data"].get("no_plan_reason") or pr.get("reason") or "").strip()
            out.append(reason or NO_PLAN)
        else:                                   # submit_failed, not_run or anything else
            reason = _one_line(pr.get("reason") or "the plan stage did not run")
            if pack.numbers_in(reason) or wording_problems(reason) or any(d in reason for d in pack.DASHES):
                reason = PLAN_REASON_WITHHELD   # an error text with a figure must not block the pack
            out.append(f"{NO_PLAN} - {_cut(reason, PLAN_REASON_WORDS)}")
        return out
    return v1_lines or [NOT_AVAILABLE]


def _licence_lines(ctx):
    lic = ctx.get("licence") or {}
    rows = lic.get("rows") or []
    if not rows:
        return [f"Licence cost (synthetic): {NOT_AVAILABLE}"]
    q = lic.get("quarter", "")
    out = [f"Licence cost for {q} (synthetic) beside verified net hours:", "",
           "| Function | Licence cost this quarter, GBP (synthetic) | Verified net hours | "
           "Capacity redeployed to (synthetic) |", "|---|---|---|---|"]
    none_hours = all(r.get("verified_net_hours") is None for r in rows)
    for r in rows:
        hours = "-" if r.get("verified_net_hours") is None else pack._fmt(r["verified_net_hours"])
        cost = f"{Decimal(str(r['quarter_cost_gbp'])):,.2f}"
        out.append(f"| {r['function']} | {cost} | {hours} | {r['capacity_redeployed_to']} |")
    if none_hours and lic.get("firm_total_net_hours") is not None:
        out.append(f"| All functions (firm total) | - | {pack._fmt(lic['firm_total_net_hours'])} | - |")
    out += ["", NEVER_NETTED]
    return out


def _follow_up_lines(ctx):
    out = []
    for r in ctx.get("follow_ups") or []:
        out.append(f"Follow-up check: {r['function']}, intervention approved in week {r['approval_week']}.")
        if r.get("status") != "complete":
            out += [f"Insufficient data: {r.get('reason', '')}", r.get("caveat", "")]
        else:
            out += [f"Weekly active rate, weeks {r['baseline_weeks']} then weeks {r['comparison_weeks']}:",
                    f"- {r['function']}: {r['function_baseline_pct']}% then {r['function_comparison_pct']}% "
                    f"(change {r['function_change_points']} points)",
                    f"- Rest of the firm: {r['rest_of_firm_baseline_pct']}% then "
                    f"{r['rest_of_firm_comparison_pct']}% (change {r['rest_of_firm_change_points']} points)",
                    f"Difference: {r['difference_points']} points; threshold {r['threshold_points']} points.",
                    f"Result: {r['result']}.", r["caveat"]]
        out.append("")
    while out and not out[-1]:
        out.pop()
    return out


def _is_top_finding(side, tf):
    return ("statement" in tf and side.get("slot") == tf.get("slot")
            and all(side.get(k) == tf.get(k) for k in ("factor", "about", "support")))


def _section_9_lines(ctx, lim):
    j = ctx.get("join") or {}
    by = _outcomes(ctx)
    out = []
    conflicts = j.get("figure_conflicts") or []
    if conflicts:
        out += [f"**{FIGURES_DISAGREE}**", ""]
        for c in conflicts:
            vals = "; ".join(f"{_val(v)} ({_slot_label(by.get(v.get('slot'), {}))} {v.get('run_id', '')})"
                             for v in c["values"])
            out.append(f"- {c['measure']}, {c['group']}, {c['period']}: {vals}")
        out.append("")
    interp = j.get("interpretation_conflicts") or []
    if interp:
        tf = j.get("top_finding") or {}
        out += [f"**{DISAGREE}**", ""]
        rows_left, more = lim["rows"], False
        for c in interp:
            sides = c.get("sides") or []
            if more or len(sides) > rows_left:      # this one and every later one: counted, not shown
                more = True
                continue
            rows_left -= len(sides)
            out += [f"{c['kind']}; about {c['about']}. Both sides are shown; the page does not choose.", ""]
            if lim["side"]:
                out += ["| Investigator run | Factor | About | Support | Statement |", "|---|---|---|---|---|"]
            else:
                out += ["| Investigator run | Factor | About | Support |", "|---|---|---|---|"]
            for s in sides:
                row = (f"| {s.get('menu_id', '')} {s.get('run_id', '')} | {s['factor']} | {s['about']} | "
                       f"{s['support']} |")
                if lim["side"]:
                    facts = _facts_of(by.get(s.get("slot")))
                    row += " " + (SEE_TOP if _is_top_finding(s, tf) else
                                  _model_text(s["statement"], facts, lim["side"])) + " |"
                out.append(row)
            out.append("")
        if not lim["side"]:
            out += [SIDES_LEFT_OUT, ""]
        if more:
            out += [MORE_DISAGREEMENTS, ""]
    na = j.get("not_available") or []
    if na:
        out += [f"**{NOT_AVAILABLE}**", ""]
        for n in na:
            vals = " ".join(str(v) for v in (n.get("slots") or {}).values())
            out.append(f"- {n.get('menu_id', '')} {vals}".rstrip() + f": {NOT_AVAILABLE} ({n.get('status', '')})")
        out.append("")
    while out and not out[-1]:
        out.pop()
    return out


def _run_ids(ctx):
    seen = []
    for o in ctx.get("outcomes") or []:
        ids = [a.get("run_id") for a in o.get("attempts") or []] or [o.get("run_id")]
        for i in ids:
            if i and i not in seen:
                seen.append(i)
    return seen


def render(ctx):
    """The page, with model-written text cut at the loosest level that keeps the page within
    MAX_WORDS_V2. If even the tightest level is over (the code-written sections alone are too
    long), the tightest page is returned and check_pack reports the word count."""
    text = ""
    for lim in LEVELS:
        text = _render(ctx, lim)
        if pack._words(text) <= MAX_WORDS_V2:
            break
    return text


def _render(ctx, lim):
    base = ctx["base_run"]
    s = base["sections"]
    v1 = _v1_sections(base)
    ad, vr = s.get("adoption", {}), s.get("value_risk", {})
    as_of = (ad.get("data") or vr.get("data") or {}).get("as_of_date", "unknown")
    dec = ctx["decisions"]
    steer = (ctx.get("steer") or "").strip()
    v2 = _one_line(ctx.get("versions_v2") or "")
    L = [f"# Steering pack (DRAFT) - week to {as_of}", "",
         f"Synthetic data - Fictional Services (fictional organisation) | Pack run {ctx['pack_run_id']} | "
         f"Base run {base['run_id']} | Versions: {base['versions']}" + (f" | v2: {v2}" if v2 else ""),
         "Status: Draft for approval A5 (programme lead). Not shared with anyone."]
    if ctx.get("hold"):
        L.append(f"**{FIGURES_DISAGREE}**")
    L += ["", "**The ask:** approve this pack for sharing with the steering group (A5), and take the "
          f"decisions below. Decisions are capped at {pack.MAX_DECISIONS}; anything else is listed as "
          "also pending.", "",
          "## Headline", pack.headline_facts(base) + (" " + steer if steer else f" Steer: {NOT_AVAILABLE}"), "",
          "## Decisions needed this week", "",
          "| # | Decision | Tier | Who decides | Options | If not decided |", "|---|---|---|---|---|---|"]
    for n, d in enumerate(dec["needed"][:pack.MAX_DECISIONS], start=1):
        L.append(f"| {n} | {d['decision']} | Tier {d.get('tier', _tier(d))} | {d['who']} | "
                 f"{d['options']} | {d['if_not_decided']} |")
    if not dec["needed"]:
        L.append("| - | Nothing is waiting for a decision | - | - | - | - |")
    pending = _also_pending(dec)
    if pending:
        shown = 0
        L += ["", "Also pending, by tier:"]
        by = dec.get("also_pending_by_tier") or {}
        for t in (1, 2, 3):
            items = (by.get(t) or by.get(str(t)) or [])[:max(pack.MAX_ALSO_PENDING - shown, 0)]
            shown += len(items)
            if items:
                L.append(f"- Tier {t} - {TIER_NAMES[t]}: " + "; ".join(d["decision"] for d in items))
        if len(pending) > shown:
            L.append("- and more (python tower.py decisions)")
    L += ["", "## Top finding"] + _top_finding_lines(ctx, lim)
    L += ["", "## Adoption"] + v1.get("Adoption", [f"{NOT_AVAILABLE}: no data"])
    L += ["", "## Value"] + v1.get("Value", [f"{NOT_AVAILABLE}: no data"]) + [""] + _licence_lines(ctx)
    L += ["", "## Risks and overdue conditions"] + v1.get("Risks and overdue conditions",
                                                          [f"{NOT_AVAILABLE}: no data"])
    fu = _follow_up_lines(ctx)
    if fu:
        L += ["", "## Follow-up check"] + fu
    L += ["", "## Proposed intervention"] + _plan_lines(ctx, v1)
    if _needs_section_9(ctx):
        L += ["", "## " + SECTION_9, ""] + _section_9_lines(ctx, lim)
    L += ["", "## How sure are we"] + [f"- {x}" for x in pack.confidence_lines(base)]
    runs = _run_ids(ctx)
    src = [pack.sources_line(base),
           "Investigator runs: " + (", ".join(runs) if runs else "none") + f". Pack run {ctx['pack_run_id']}.",
           "Synthetic data - Fictional Services."]
    origin = ctx.get("labels_origin")
    if origin == "planted":
        src.append(LABELS_PLANTED)
    elif origin == "missing":
        src.append(LABELS_MISSING)
    L += ["", "## Sources"] + src
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------
# Provenance and checks
# ---------------------------------------------------------------------------

def _hypothesis_fact_ids(outcome, factor, about):
    ids = []
    for h in ((outcome or {}).get("report") or {}).get("hypotheses") or []:
        if h.get("factor") == factor and h.get("about") == about:
            ids += list(h.get("evidence_for") or []) + list(h.get("evidence_against") or [])
            ids += FACT_RX.findall(h.get("statement", "")) + FACT_RX.findall(h.get("would_settle", ""))
    return ids


def _displayed_numbers(ctx):
    """Values of the facts the page shows: cited by a displayed hypothesis, or named in a figure conflict."""
    by = _outcomes(ctx)
    j = ctx.get("join") or {}
    out = set()

    def add(slot, ids, labels=False):
        """The value of each fact, and any digit in its unit ("points on a 1 to 5 scale"). With
        labels, also the digits in the ledger's own measure, group and period text, which the
        two evidence lines show ("weeks 23 to 26"). All of it is written by tool code."""
        facts = _facts_of(by.get(slot))
        for i in ids:
            if i in facts:
                f = facts[i]
                out.update(pack.numbers_in(str(f.get("value", ""))))
                out.update(pack.numbers_in(str(f.get("unit", ""))))
                if labels:
                    for k in ("measure", "group", "period"):
                        out.update(pack.numbers_in(str(f.get(k, ""))))

    tf = j.get("top_finding") or {}
    if "statement" in tf:
        add(tf.get("slot"), list(tf.get("fact_ids") or [])
            + _hypothesis_fact_ids(by.get(tf.get("slot")), tf.get("factor"), tf.get("about"))
            + FACT_RX.findall(tf.get("statement", "")))
        shown = [e.get("id") if isinstance(e, dict) else e
                 for e in (tf.get("evidence_for"), tf.get("evidence_against"))]
        add(tf.get("slot"), [i for i in shown if isinstance(i, str)], labels=True)
    elif tf.get("no_finding_reason"):
        add(tf.get("slot"), FACT_RX.findall(tf["no_finding_reason"]))
    for c in j.get("interpretation_conflicts") or []:
        for s in c.get("sides") or []:
            add(s.get("slot"), _hypothesis_fact_ids(by.get(s.get("slot")), s.get("factor"), s.get("about"))
                + FACT_RX.findall(s.get("statement", "")))
    for c in j.get("figure_conflicts") or []:
        for v in c.get("values") or []:
            out.update(pack.numbers_in(str(v.get("value", ""))))
    return out


def allowed_numbers(ctx):
    dec = ctx["decisions"]
    d = {"needed": dec["needed"], "also_pending": _also_pending(dec)}
    out = set(pack.allowed_numbers(ctx["base_run"], d))
    out |= _displayed_numbers(ctx)
    out |= pack.numbers_in(_canon(ctx.get("licence") or {}))
    out |= pack.numbers_in(_canon(ctx.get("follow_ups") or []))
    out |= pack.numbers_in(_one_line(ctx.get("versions_v2") or ""))      # "config_v2 2.0-t37" in the header
    w = _dec(ctx.get("week"))
    if w is not None:
        out.add(w)
    return out


def _decision_rows(text):
    m = re.search(r"^## Decisions needed this week\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return len(re.findall(r"^\| \d+ \|", m.group(1), re.M)) if m else 0


def check_pack(text, ctx):
    """Every check on the finished text. Returns (problems, figures checked)."""
    problems = []
    required = ["## Headline", "## Decisions needed this week", "## Top finding", "## Adoption", "## Value",
                "## Risks and overdue conditions", "## Proposed intervention", "## How sure are we",
                "## Sources"]
    if ctx.get("follow_ups"):
        required.append("## Follow-up check")
    if _needs_section_9(ctx):
        required.append("## " + SECTION_9)
    for h in required:
        if h not in text:
            problems.append(f"missing section '{h}'")
    positions = [text.find(h) for h in HEADINGS if h in text]
    if positions != sorted(positions):
        problems.append("the sections are out of order")
    if any(ch in text for ch in pack.DASHES):
        problems.append("contains an em or en dash; use a spaced hyphen ( - )")
    n = pack._words(text)
    if n > MAX_WORDS_V2:
        problems.append(f"{n} words; one page is at most {MAX_WORDS_V2}")
    if _decision_rows(text) > pack.MAX_DECISIONS:
        problems.append(f"more than {pack.MAX_DECISIONS} decision rows")
    found = pack.numbers_in(TIER_LABEL_RX.sub(" ", text))
    unmatched = sorted(found - allowed_numbers(ctx))
    if unmatched:
        problems.append("figures not found in the evidence (provenance check): "
                        + ", ".join(str(x) for x in unmatched))
    if ctx.get("steer"):
        problems += [f"steer: {p}" for p in check_steer(ctx["steer"], ctx["base_run"])]
    problems += wording_problems(text)
    if not pack.figure_sources(text):
        problems.append("no checkable figure was found, so the A5 check question cannot be set")
    if ctx.get("hold"):
        if FIGURES_DISAGREE not in text:
            problems.append(f"the figures disagree but the page does not say '{FIGURES_DISAGREE}'")
        for c in (ctx.get("join") or {}).get("figure_conflicts") or []:
            for v in c["values"]:
                if str(v["value"]) not in text:
                    problems.append(f"the conflicting value {v['value']} is not shown")
    return problems, len(found)
