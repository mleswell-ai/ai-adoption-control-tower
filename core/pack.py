"""
Steering pack (T13) - the Chief of Staff's one-page draft for approval A5.

Three steps, each a command (tower.py pack ...):

  start    Runs route R1's handlers in the fixed order routing.csv gives:
           Adoption Analyst, then Value and Risk, then Change and Enablement
           for the top issue. Each specialist hands back structured data,
           never free text (R13.7). The top issue is chosen by a fixed rule
           (top_issue), not by the model (R13.2). Saves outputs/steering/
           runs/RUN-....json. If a specialist fails, its section is marked
           "not available this week" and the run carries on (R13.7).
  draft    Builds the pack from the run plus a short narrative file that
           Claude writes (a headline and a two or three sentence summary of
           the intervention). Shows the result of every check. Writes nothing
           to the data files.
  submit   Builds it again, runs every check, freezes it as outputs/steering/
           SP-nnnn.md with its SHA-256 fingerprint in the Decision Log, and
           raises approval A5 for the programme lead.

The checks (all deterministic):
  - figure provenance (R13.3): every number in the pack must appear in the
    run's structured data or the decisions list built from the data files.
    One unmatched number blocks the pack. Turns failure mode F1 ("the model
    invents a number") from an instruction into a control. Verification
    failures are among the commonest in multi-agent systems (Cemri et al.,
    2025, arXiv:2503.13657, MAST taxonomy; moderate);
  - required sections, one page (a word limit), at most 3 decisions with the
    rest listed as "also pending", the ask stated first (R13.4; Chartered
    Governance Institute and Board Intelligence, 2026, Effective board
    reporting; Ancker et al., 2017, alert fatigue; moderate for the structure,
    weak to moderate for the cap of 3, which is a judgement call);
  - narrative rules: one-sentence headline, short summary, no causes stated
    as fact, nothing described as sent or approved, no money, no em dashes.
    These catch listed patterns only, so the A5 card asks the approver to
    check one figure themselves (R13.5).

A5 approval (R13.5): before approving, the programme lead must answer one
check question - which figure they checked against its source, and whether it
matched. The answer must quote a figure from the pack's provenance list, and
an approval is refused if the answer says it did not match. A 2025 systematic
review of 35 experiments found accountability measures alone did not improve
verification, while cognitive forcing steps did (Romeo and Conti, 2025, AI
and Society; moderate). Applied to A5 only, once a week, because forcing
steps cost user satisfaction (Bucinca, Malaya and Gajos, 2021).

Standard-library Python only.
"""

import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

from core import decision_log, router
from core.store import check_writable, next_id, read_rows, safe, write_rows

PROJECT_DIR = Path(__file__).resolve().parent.parent
AGENT = "Chief of Staff"
RUN_DIR = Path("outputs") / "steering" / "runs"
DRAFT_DIR = Path("outputs") / "steering" / "drafts"
FROZEN_DIR = Path("outputs") / "steering"
STEERING_INTENT = "R1"
MAX_DECISIONS = 3                      # judgement call within the CGI guidance (R13.4)
MAX_ALSO_PENDING = 5                   # the rest are counted, so the pack stays one page
MAX_WORDS = 800                        # about one printed page with two tables
STEER_WORDS = (6, 30)
SUMMARY_MAX_WORDS = 70
SUMMARY_MAX_SENTENCES = 3
NOT_AVAILABLE = "Not available this week"

# The pack's figures: decimals, whole numbers and numbers with thousands commas.
NUMBER = re.compile(r"(?<![A-Za-z0-9.])\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![A-Za-z0-9.])\d+(?:\.\d+)?")
# Identifiers are not figures: A5, APR-0001, UC-004, C-007, R-001, PLAN-0001,
# SP-0001, LOG-000001, RUN-..., PACK-..., and long hex fingerprints.
IDENTIFIER = re.compile(r"\b(?:[A-Z]{1,5}-[0-9A-Za-z]+|A[1-8]|R[0-9]|[0-9a-f]{12,64})\b")
# Lists, so they catch listed patterns only (stated in the README). Extended
# after QA round 1 found wordings that got through.
CAUSAL = re.compile(r"\b(because|caused by|due to|driven by|as a result of|the reasons? (is|are)|"
                    r"is why|explains? why|leads? to|led to|owing to|thanks to|since(?!\s+(?:week\b|\d|\{|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\b))|stems? from|"
                    r"resulting from|result of|on account of|is down to|attributable|blame[ds]?)\b", re.I)
DONE_CLAIM = re.compile(r"\b(approved|sent|shared|published|circulated|signed off|sign-off|agreed|"
                        r"endorsed|emailed|e-mailed|went out|gone out|went to|rolled out|launched|"
                        r"distributed|announced|told (all|every))\b", re.I)
MONEY = re.compile(r"[£$€]|\b(gbp|pounds?|cost|costs|savings?|saved money|roi|return on investment|"
                   r"cash|money|fees?|budget|revenue|profit|worth|financial benefit)\b", re.I)
NUMBER_WORDS = re.compile(r"\b(zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
                          r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|"
                          r"forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion|"
                          r"half|quarter|third|dozen|double|treble|triple|per ?cent|percent)\b", re.I)
# Direction words. "lead" alone is left out because "the Finance lead" is a role.
RISE = re.compile(r"\b(rose|risen|rising|rises|grew|grow(s|ing)?|increas\w*|improv\w*|recover\w*|"
                  r"ahead|leading|strong\w*)\b", re.I)
FALL = re.compile(r"\b(fell|fall(s|ing|en)?|drop\w*|declin\w*|stall\w*|behind|lag\w*|"
                  r"weak\w*|slow\w*|worse\w*)\b", re.I)
DASHES = ("\u2014", "\u2013")       # em and en dash, written as codes


class PackError(Exception):
    """The pack could not be built or submitted. Nothing was written."""


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def _canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def file_fingerprint(path):
    from core import change
    return change.file_fingerprint(path)


def numbers_in(text):
    """Every figure in a piece of text, normalised (3,903 -> 3903; 34.0 -> 34)."""
    text = IDENTIFIER.sub(" ", str(text))
    out = set()
    for m in NUMBER.finditer(text):
        try:
            out.add(Decimal(m.group().replace(",", "")).normalize())
        except InvalidOperation:
            pass
    return out


def _paths(project_dir):
    d = Path(project_dir) / "data"
    return {"approvals": d / "approvals.csv", "log": d / "decision_log.csv"}


def _config(project_dir):
    return decision_log.load_config(project_dir)


def _words(text):
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'%.,\-]*", text))


def _sentences(text):
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]


def _fmt(v):
    """A figure exactly as the specialist returned it (34.0 stays 34.0)."""
    return f"{v:,}" if isinstance(v, int) and not isinstance(v, bool) else str(v)


def _signed(v):
    return ("+" if v > 0 else "") + str(v)


# ---------------------------------------------------------------------------
# 1. The handlers, run in the order routing.csv gives (R13.2)
# ---------------------------------------------------------------------------

def _adoption(project_dir, log):
    from core import adoption, adoption_cli
    r = adoption.analyse(project_dir)
    groups = []
    for g in r["usage"]["groups"]:
        row = {k: g.get(k) for k in ("group", "headcount", "latest_rate_pct", "previous_rate_pct",
                                     "change_points", "gap_to_rest_points", "status",
                                     "falling_blocks_in_a_row", "stalling_since_week")}
        row["all_stall_checks_met"] = bool(g.get("stall_checks")) and all(g["stall_checks"].values())
        groups.append(row)
    shifts = []
    for g in r["sentiment"].get("groups", []):
        concern = g.get("shifts_of_concern") or []
        if concern:
            shifts.append({"group": g["group"], "measures": [
                {"measure": k, "label": g["measures"][k]["label"],
                 "earlier": g["measures"][k]["earlier"], "latest": g["measures"][k]["latest"],
                 "change": g["measures"][k]["change"]} for k in concern]})
    if log:
        adoption_cli._log(r, request="Steering pack: Adoption summary", project_dir=project_dir)
    return {"as_of_date": r["as_of_date"], "config_version": r["config_version"],
            "data_fingerprint": r["data_fingerprint"],
            "adoption_target": r["settings"]["adoption_target"],
            "min_se_multiple": r["settings"]["sentiment_threshold"]["min_se_multiple"],
            "latest_block": r["usage"]["latest_block"], "previous_block": r["usage"]["previous_block"],
            "groups": groups, "headlines": {k: r["headlines"][k] for k in
                                            ("stalling", "watch", "leading", "below_target")},
            "sentiment_months": {"earlier": r["sentiment"].get("earlier_month"),
                                 "latest": r["sentiment"].get("latest_month")},
            "sentiment_shifts_of_concern": shifts}


def _value_risk(project_dir, log):
    from core import value_risk
    r = value_risk.build_report(project_dir)
    if log:
        value_risk.log_report(r, path=_paths(project_dir)["log"], project_dir=project_dir)
    b = r["benefits"]
    return {"as_of_date": r["as_of_date"], "config_version": r["config_version"],
            "verified_total": b["verified_total"], "scenarios": r["scenarios"],
            "unverified_claims": [{k: e[k] for k in ("use_case_id", "title", "function",
                                                     "owner_role", "claimed_hours", "reason")}
                                  for e in b["unverified_claims"]],
            "overdue_conditions": [dict(c, owner_role=g["owner_role"])
                                   for g in r["overdue_conditions"] for c in g["conditions"]],
            "risks": r["risks"]["at_or_above_threshold"], "risk_threshold": r["risks"]["threshold"],
            "reporting_note": r["reporting_note"]}


def top_issue(adoption_section, target=None):
    """The fixed rule (R13.2): among functions with status Stalling, the one
    furthest below the adoption target; if none is Stalling, the same among
    Watch; otherwise none. Ties go to the earlier name alphabetically.
    A judgement call following design principle P1 (rules decide)."""
    if not adoption_section or adoption_section.get("status") != "ok":
        return None
    data = adoption_section["data"]
    target = data["adoption_target"] if target is None else target
    for status in ("Stalling", "Watch"):
        group = [g for g in data["groups"] if g["status"] == status]
        if group:
            g = sorted(group, key=lambda g: (-(target - g["latest_rate_pct"]), g["group"]))[0]
            return {"function": g["group"], "status": status,
                    "points_below_target": round(target - g["latest_rate_pct"], 1),
                    "rule": "Stalling first, then Watch; furthest below the adoption target"}
    return None


def _change(project_dir, issue):
    from core import change
    if issue is None:
        return {"function": None, "reason": "No function meets the Stalling or Watch rule this "
                                            "week, so no intervention is drafted."}
    p = change.build_pack(issue["function"], None, "", project_dir)
    change.save_pack(p, project_dir)
    return {"function": issue["function"], "pack_id": p["pack_id"],
            "plan_indicated": p["plan_indicated"], "no_plan_reason": p.get("no_plan_reason", ""),
            "starting_hypothesis": p["starting_hypothesis"],
            "flagged": [s["element"] for s in p["signals"] if s["status"] == "Flagged"],
            "pathway": p["pathway"]["recommended"], "pathway_rule": p["pathway"]["rule"],
            "first_check": p["measures_to_watch"][0]["first_check"] if p["measures_to_watch"] else "",
            "a3": p["approvals"]["A3"], "a4": p["approvals"]["A4"]}


def _section(fn):
    """Run one specialist. A failure becomes 'not available', never a guess
    (R13.7). No retry: the Python is deterministic, so a retry would fail the
    same way; Claude may retry a failed command once, then stops."""
    try:
        return {"status": "ok", "data": fn()}
    except Exception as e:                      # any specialist failure is reported, not hidden
        return {"status": "not available", "reason": f"{type(e).__name__}: {e}"[:300]}


def collect(project_dir=PROJECT_DIR, log=False):
    """Run R1's handlers in table order and return the sections."""
    table = {r["intent_id"]: r for r in router.load_table(project_dir)}
    if STEERING_INTENT not in table:
        raise PackError("routing.csv has no R1 steering pack route.")
    handlers = table[STEERING_INTENT]["handler_list"]
    expected = ["adoption_analyst", "value_risk", "change_enablement:top_issue", "steering_pack"]
    if handlers != expected:
        raise PackError(f"R1 handlers are {handlers}; this version of pack.py runs exactly "
                        f"{expected}. A change to the sequence needs A8 and a code change.")
    sections, order = {}, []
    for h in handlers[:-1]:
        order.append(h)
        if h == "adoption_analyst":
            sections["adoption"] = _section(lambda: _adoption(project_dir, log))
        elif h == "value_risk":
            sections["value_risk"] = _section(lambda: _value_risk(project_dir, log))
        elif h == "change_enablement:top_issue":
            issue = top_issue(sections.get("adoption"))
            sections["top_issue"] = issue
            sections["change"] = (_section(lambda: _change(project_dir, issue))
                                  if sections["adoption"]["status"] == "ok" else
                                  {"status": "not available",
                                   "reason": "the Adoption Analyst section is not available, so "
                                             "no top issue could be chosen"})
    return sections, order


# ---------------------------------------------------------------------------
# 2. pack start
# ---------------------------------------------------------------------------

def start(project_dir=PROJECT_DIR, request="Prepare this week's steering pack"):
    project_dir = Path(project_dir)
    paths = _paths(project_dir)
    ok, message = decision_log.verify_chain(decision_log.ensure_log(paths["log"]))
    if not ok:
        raise PackError("The Decision Log fails verification, so nothing was run. " + message)
    sections, order = collect(project_dir, log=True)
    body = {"sections": sections, "handler_order": order,
            "routing_fingerprint": router.fingerprint(project_dir),
            "versions": decision_log.rules_version(project_dir)}
    run_id = "RUN-" + _sha(_canon(body))[:12]
    run = dict(body, run_id=run_id, card="Steering pack run", synthetic_data=True)
    folder = project_dir / RUN_DIR
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{run_id}.json").write_text(json.dumps(run, indent=2, ensure_ascii=False) + "\n",
                                           encoding="utf-8")
    status = {k: v["status"] for k, v in sections.items() if isinstance(v, dict) and "status" in v}
    issue = sections.get("top_issue")
    ch = sections.get("change", {})
    decision_log.append_entry(
        request=request, agent=AGENT, entry_type="Routing", human_decision="n/a", item_ref=run_id,
        recommendation=("Ran R1 handlers in table order: " + " > ".join(order) + ". Top issue by rule: "
                        + (f"{issue['function']} ({issue['status']}, {issue['points_below_target']} "
                           f"points below target)" if issue else "none")
                        + (f"; Change and Enablement to draft a plan from {ch['data']['pack_id']}"
                           if ch.get("status") == "ok" and ch["data"].get("pack_id") else "")),
        evidence="sections: " + ", ".join(f"{k} {v}" for k, v in status.items())
                 + f"; run fingerprint {_sha(_canon(body))}",
        path=paths["log"], project_dir=project_dir)
    return run


def load_run(run_id, project_dir=PROJECT_DIR):
    if not re.fullmatch(r"RUN-[0-9a-f]{12}", run_id or ""):
        raise PackError("Name the run as RUN- followed by 12 characters (from 'pack start').")
    path = Path(project_dir) / RUN_DIR / f"{run_id}.json"
    try:
        run = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise PackError(f"{run_id} was not found. Run 'python tower.py pack start'.")
    body = {k: run[k] for k in ("sections", "handler_order", "routing_fingerprint", "versions")}
    if "RUN-" + _sha(_canon(body))[:12] != run_id:
        raise PackError(f"{run_id}.json has been edited since it was made. Run 'pack start' again.")
    return run


def _still_current(run, project_dir):
    """True if the data, settings, routing and instructions still give the same run."""
    sections, order = collect(project_dir, log=False)
    body = {"sections": sections, "handler_order": order,
            "routing_fingerprint": router.fingerprint(project_dir),
            "versions": decision_log.rules_version(project_dir)}
    return "RUN-" + _sha(_canon(body))[:12] == run["run_id"]


# ---------------------------------------------------------------------------
# 3. Decisions needed (at most 3) and also pending
# ---------------------------------------------------------------------------

def _plan_for(run, project_dir):
    """The A3 approval for the plan drafted from this run's evidence pack, if any."""
    ch = run["sections"].get("change", {})
    if ch.get("status") != "ok" or not ch["data"].get("pack_id"):
        return None
    pid = ch["data"]["pack_id"]
    plans = [r["item_ref"] for r in decision_log.read_log(_paths(project_dir)["log"])
             if r["agent"] == "Change and Enablement" and r["entry_type"] == "Recommendation"
             and f"pack: {pid};" in r["evidence"] and r["item_ref"].startswith("PLAN-")]
    if not plans:
        return None
    a3 = [a for a in read_rows(_paths(project_dir)["approvals"])
          if a["approval_type"] == "A3" and a["item_ref"] == plans[-1]]
    return a3[-1] if a3 else None


def decisions(run, project_dir=PROJECT_DIR):
    """Every open decision, ranked by a fixed rule (a judgement call):
    1 Red-tier use-case approvals (A1, A2); 2 this week's intervention plan
    (A3); 3 overdue conditions, longest overdue first; 4 other pending
    approvals, oldest first; 5 unverified benefit claims. The first
    MAX_DECISIONS are 'decisions needed'; the rest are 'also pending'."""
    project_dir = Path(project_dir)
    approvers = _config(project_dir).get("approvers", {})
    register = {r["use_case_id"]: r for r in read_rows(project_dir / "data" / "use_case_register.csv")}
    plan = _plan_for(run, project_dir)
    vr = run["sections"].get("value_risk", {})
    ch = run["sections"].get("change", {}).get("data") or {}
    items = []
    from core import approvals as approvals_mod
    for a in approvals_mod.pending(project_dir):
        reg = register.get(a["item_ref"], {})
        who = f"{a['approver_name']} ({a['approver_role']})"
        if a["approval_type"] in ("A1", "A2") and reg.get("tier") == "Red":
            items.append((1, a["created"], {
                "decision": f"Approve or reject {a['item_ref']} '{reg.get('title', '')}' (Red tier, "
                            f"{a['approval_type']}, {a['approval_id']})",
                "who": who, "options": "Approve with its conditions; or reject",
                "if_not_decided": f"{a['item_ref']} stays Proposed and cannot be used"}))
        elif plan and a["approval_id"] == plan["approval_id"]:
            items.append((2, a["created"], {
                "decision": f"Approve or reject the {ch.get('function')} intervention plan "
                            f"{a['item_ref']} ({a['approval_id']}, A3)",
                "who": who, "options": f"Approve (A4 then goes to the {ch.get('function')} lead for "
                                       "the messages); or reject with reasons",
                "if_not_decided": f"no {ch.get('function')} intervention starts before the first "
                                  f"check ({ch.get('first_check', '')})"}))
        else:
            items.append((4, a["created"], {
                "decision": f"{a['approval_type']} for {a['item_ref']} ({a['approval_id']})",
                "who": who, "options": "Approve or reject",
                "if_not_decided": f"{a['item_ref']} stays as it is"}))
    if vr.get("status") == "ok":
        for c in sorted(vr["data"]["overdue_conditions"], key=lambda c: -c["days_overdue"]):
            role = c["owner_role"]
            items.append((3, f"{999999 - c['days_overdue']:06d}", {
                "decision": f"Complete or escalate {c['condition_id']} for {c['use_case_id']} "
                            f"({c['use_case_title']}): {c['condition']}, {c['days_overdue']} days overdue",
                "who": f"{approvers.get(role, '')} ({role})",
                "options": "Owner completes it, then a person raises A7 to close it; or the "
                           f"programme lead pauses {c['use_case_id']} until it is done",
                "if_not_decided": f"{c['use_case_id']} keeps running without this condition met"}))
        for e in vr["data"]["unverified_claims"]:
            items.append((5, e["use_case_id"], {
                "decision": f"Verify a baseline for {e['use_case_id']} ({e['title']}) or leave its "
                            f"{e['claimed_hours']} claimed hours uncounted",
                "who": f"{approvers.get(e['owner_role'], '')} ({e['owner_role']}) and "
                       f"{approvers.get('Programme lead', '')} (Programme lead), A6",
                "options": "Measure a baseline, then a person raises A6; or keep it out of the "
                           "verified total",
                "if_not_decided": f"{e['claimed_hours']} claimed hours stay out of the verified total"}))
    ranked = [d for _, _, d in sorted(items, key=lambda x: (x[0], x[1]))]
    return {"needed": ranked[:MAX_DECISIONS], "also_pending": ranked[MAX_DECISIONS:],
            "plan": plan}


# ---------------------------------------------------------------------------
# 4. Building the pack text
# ---------------------------------------------------------------------------

NARRATIVE_LABELS = ("Run", "Steer", "Intervention summary")


def read_narrative(path):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise PackError(f"The narrative file cannot be read: {e}")
    found = {}
    for label in NARRATIVE_LABELS:
        m = re.search(rf"^\s*\**{label}\**\s*:\s*(.+?)\s*$", text, re.M | re.I)
        found[label] = m.group(1).strip() if m else ""
    return found, text


def headline_facts(run):
    """The headline's facts, written by code from the run (QA round 1: when
    Claude wrote them, a figure could be attached to the wrong function)."""
    s = run["sections"]
    parts = []
    ad = s.get("adoption", {})
    if ad.get("status") == "ok":
        d = ad["data"]
        by = {g["group"]: g for g in d["groups"]}
        issue = s.get("top_issue")
        if issue:
            g = by[issue["function"]]
            since = f" since week {g['stalling_since_week']}" if g.get("stalling_since_week") else ""
            parts.append(f"{g['group']} is {g['status']}{since} at {_fmt(g['latest_rate_pct'])}% weekly "
                         f"active against a {d['adoption_target']}% target")
        else:
            parts.append("No function is Stalling or on Watch")
        for name in d["headlines"]["leading"]:
            parts.append(f"{name} is Leading at {_fmt(by[name]['latest_rate_pct'])}%")
    else:
        parts.append("Adoption figures are not available this week")
    vr = s.get("value_risk", {})
    if vr.get("status") == "ok":
        v = vr["data"]
        not_counted = sum(e["claimed_hours"] for e in v["unverified_claims"])
        parts.append(f"{_fmt(v['verified_total']['net_hours'])} verified net hours"
                     + (f", with {_fmt(not_counted)} claimed hours not counted" if not_counted else ""))
    return "; ".join(parts) + "."


def confidence_lines(run):
    """How sure the pack is of each finding, by fixed rules (R13.4). The
    ratings are judgement calls; the reason for each is shown."""
    out = []
    ad = run["sections"].get("adoption", {})
    if ad.get("status") == "ok":
        d = ad["data"]
        for g in d["groups"]:
            if g["status"] == "Stalling":
                n = g["falling_blocks_in_a_row"]
                level = "High" if g["all_stall_checks_met"] and n >= 3 else "Moderate"
                out.append(f"{g['group']} stall: {level} - all four stall checks met; {n} falling "
                           "4-week blocks in a row")
            if g["status"] == "Leading":
                out.append(f"{g['group']} leading: Moderate - {_fmt(g['latest_rate_pct'])}% in weeks "
                           f"{d['latest_block']['weeks']}, above target; shows use, not good use "
                           "or its cause")
        for s in d["sentiment_shifts_of_concern"]:
            out.append(f"{s['group']} pulse shifts ({', '.join(m['label'] for m in s['measures'])}): "
                       f"Moderate - one comparison of {d['sentiment_months']['earlier']} with "
                       f"{d['sentiment_months']['latest']}; each change at least "
                       f"{d['min_se_multiple']} standard errors")
    if run["sections"].get("value_risk", {}).get("status") == "ok":
        out.append("Verified net hours: High for what is counted - benefits with a verified baseline "
                   "only; the cautious and downside figures are fixed factors, not forecasts")
    return out


def render(run, narrative, dec, plan_status):
    s = run["sections"]
    ad, vr, ch = s.get("adoption", {}), s.get("value_risk", {}), s.get("change", {})
    as_of = (ad.get("data") or vr.get("data") or {}).get("as_of_date", "unknown")
    L = [f"# Steering pack (DRAFT) - week to {as_of}", "",
         f"Synthetic data - Fictional Services (fictional organisation) | Run {run['run_id']} | "
         f"Versions: {run['versions']}",
         "Status: Draft for approval A5 (programme lead). Not shared with anyone.", "",
         "**The ask:** approve this pack for sharing with the steering group (A5), and take the "
         f"decisions below. Decisions are capped at {MAX_DECISIONS}; anything else is listed as "
         "also pending.", "",
         "## Headline", headline_facts(run) + (" " + narrative["Steer"] if narrative["Steer"] else ""), "",
         "## Decisions needed this week", "",
         "| # | Decision | Who decides | Options | If not decided |", "|---|---|---|---|---|"]
    for n, d in enumerate(dec["needed"], start=1):
        L.append(f"| {n} | {d['decision']} | {d['who']} | {d['options']} | {d['if_not_decided']} |")
    if not dec["needed"]:
        L.append("| - | Nothing is waiting for a decision | - | - | - |")
    if dec["also_pending"]:
        shown = dec["also_pending"][:MAX_ALSO_PENDING]
        more = len(dec["also_pending"]) - len(shown)
        L += ["", "Also pending: " + "; ".join(d["decision"] for d in shown)
              + (f"; and {more} more (python tower.py decisions)" if more else "") + "."]
    L += ["", "## Adoption"]
    if ad.get("status") == "ok":
        d = ad["data"]
        L += [f"Weekly active rate, weeks {d['latest_block']['weeks']} ({d['latest_block']['from']} to "
              f"{d['latest_block']['to']}), against a target of {d['adoption_target']}%.", "",
              "| Function | Weekly active % | Change (points) | Status |", "|---|---|---|---|"]
        for g in d["groups"]:
            since = f" since week {g['stalling_since_week']}" if g.get("stalling_since_week") else ""
            L.append(f"| {g['group']} | {_fmt(g['latest_rate_pct'])} | {_signed(g['change_points'])} | "
                     f"{g['status']}{since} |")
        for sh in d["sentiment_shifts_of_concern"]:
            parts = [f"{m['label']} {m['earlier']} to {m['latest']}" for m in sh["measures"]]
            L.append("")
            L.append(f"Pulse shifts of concern, {sh['group']} ({d['sentiment_months']['earlier']} to "
                     f"{d['sentiment_months']['latest']}): " + "; ".join(parts) + ".")
    else:
        L.append(f"{NOT_AVAILABLE}: {ad.get('reason', 'no data')}")
    L += ["", "## Value"]
    if vr.get("status") == "ok":
        v = vr["data"]
        t, sc = v["verified_total"], v["scenarios"]
        L.append(f"Verified net hours: {_fmt(t['net_hours'])} (claimed {_fmt(t['claimed_hours'])}, less "
                 f"{_fmt(t['checking_hours'])} checking and {_fmt(t['rework_hours'])} rework). Cautious "
                 f"{_fmt(sc.get('cautious_hours'))}; downside {_fmt(sc.get('downside_hours'))}. "
                 + v["reporting_note"])
        for e in v["unverified_claims"]:
            L.append(f"Not counted: {e['use_case_id']} {e['title']}, {_fmt(e['claimed_hours'])} claimed "
                     f"hours ({e['reason']}).")
    else:
        L.append(f"{NOT_AVAILABLE}: {vr.get('reason', 'no data')}")
    L += ["", "## Risks and overdue conditions"]
    if vr.get("status") == "ok":
        v = vr["data"]
        for r in v["risks"]:
            L.append(f"- {r['risk_id']} ({r['use_case_id']}, {r['owner_role']}): {r['description']}; "
                     f"score {r['score']}; listed because {r['listed_because']}.")
        for c in v["overdue_conditions"]:
            L.append(f"- {c['condition_id']} ({c['use_case_id']}, {c['owner_role']}): {c['condition']}; "
                     f"due {c['due_date']}, {c['days_overdue']} days overdue.")
    else:
        L.append(f"{NOT_AVAILABLE}: {vr.get('reason', 'no data')}")
    L += ["", "## Proposed intervention"]
    if ch.get("status") == "ok" and ch["data"].get("function"):
        c = ch["data"]
        issue = s["top_issue"]
        L.append(f"Top issue by rule: {c['function']} ({issue['status']}, "
                 f"{issue['points_below_target']} points below target). Starting hypothesis "
                 f"{c['starting_hypothesis']} (a hypothesis to test); pathway {c['pathway']}. "
                 f"Evidence pack {c['pack_id']}.")
        L.append(f"Plan: {plan_status}.")
        L.append(narrative["Intervention summary"] or NOT_AVAILABLE)
    elif ch.get("status") == "ok":
        L.append(ch["data"]["reason"])
    else:
        L.append(f"{NOT_AVAILABLE}: {ch.get('reason', 'no data')}")
    L += ["", "## How sure are we"] + [f"- {x}" for x in confidence_lines(run)]
    L += ["", "## Sources", sources_line(run)]
    return "\n".join(L) + "\n"


def sources_line(run):
    s = run["sections"]
    out = []
    ad = s.get("adoption", {})
    if ad.get("status") == "ok":
        d = ad["data"]
        out.append(f"usage_weekly.csv and staff.csv, weeks {d['previous_block']['weeks']} and "
                   f"{d['latest_block']['weeks']}; pulse_monthly.csv {d['sentiment_months']['earlier']} "
                   f"and {d['sentiment_months']['latest']}; data fingerprint {d['data_fingerprint']}")
    if s.get("value_risk", {}).get("status") == "ok":
        out.append("benefits_log.csv, use_case_register.csv, conditions.csv and risks.csv as of "
                   + s["value_risk"]["data"]["as_of_date"])
    if (s.get("change", {}).get("data") or {}).get("pack_id"):
        out.append(f"Change and Enablement evidence pack {s['change']['data']['pack_id']}")
    out.append(f"approvals.csv when submitted; run {run['run_id']}")
    return "; ".join(out) + "."


def allowed_numbers(run, dec):
    return numbers_in(_canon(run["sections"])) | numbers_in(_canon(dec["needed"] + dec["also_pending"])) \
        | numbers_in(run["versions"]) | {Decimal(MAX_DECISIONS)}


NEGATION = re.compile(r"\b(nothing|not|never|no|none|neither)\b(\W+\w+){0,2}\W*$", re.I)


def _claims(pattern, text):
    """Matches of a pattern, ignoring any negated just before it ("Nothing has
    been sent" is allowed; "The plan has been approved" is not)."""
    return [m.group() for m in pattern.finditer(text) if not NEGATION.search(text[:m.start()])]


DIRECTION_WINDOW = 5      # words after a function name that describe it (judgement call)


def _function_phrases(text):
    """(function, the few words after its name in the same clause), so a
    direction word is tied to the function it describes. "Finance, where
    worry is rising" is not read as Finance rising."""
    from core.router import functions_named
    out = []
    for clause in re.split(r"[,;:.!?]|\b(?:and|but|while|whereas|where)\b", text):
        for fn in functions_named(clause):
            name = "bd" if fn.startswith("Business") and not re.search(r"business", clause, re.I) else fn
            m = re.search(re.escape(name.split()[0]), clause, re.I)
            if m:
                after = re.findall(r"[A-Za-z'\-]+", clause[m.end():])[:DIRECTION_WINDOW]
                out.append((fn, " ".join(after)))
    return out


def check_narrative(narr, run):
    """Claude writes only the steer (one sentence) and the intervention
    summary. Neither may contain figures: every figure comes from code."""
    problems = []
    if narr["Run"] != run["run_id"]:
        problems.append(f"the narrative must start 'Run: {run['run_id']}'")
    steer, summary = narr["Steer"], narr["Intervention summary"]
    if not steer:
        problems.append("no 'Steer:' line")
    else:
        n = _words(steer)
        if not STEER_WORDS[0] <= n <= STEER_WORDS[1] or len(_sentences(steer)) != 1:
            problems.append(f"the steer must be one sentence of {STEER_WORDS[0]} to {STEER_WORDS[1]} "
                            f"words (it has {n} words, {len(_sentences(steer))} sentences)")
    has_plan = (run["sections"].get("change", {}).get("data") or {}).get("pack_id")
    if has_plan and not summary:
        problems.append("no 'Intervention summary:' line")
    if summary and (_words(summary) > SUMMARY_MAX_WORDS or len(_sentences(summary)) > SUMMARY_MAX_SENTENCES):
        problems.append(f"the intervention summary must be at most {SUMMARY_MAX_SENTENCES} sentences "
                        f"and {SUMMARY_MAX_WORDS} words")
    status = {}
    ad = run["sections"].get("adoption", {})
    if ad.get("status") == "ok":
        status = {g["group"]: g["status"] for g in ad["data"]["groups"]}
    for label, text in (("steer", steer), ("intervention summary", summary)):
        if not text:
            continue
        if re.search(r"\d", IDENTIFIER.sub(" ", text)) or NUMBER_WORDS.search(text):
            problems.append(f"the {label} contains a figure; figures come only from the code-built "
                            "parts of the pack")
        hit = CAUSAL.search(text)
        if hit:
            problems.append(f"the {label} states a cause ('{hit.group()}'); offer possible "
                            "explanations to check instead")
        done = _claims(DONE_CLAIM, text)
        if done:
            problems.append(f"the {label} describes something as done ('{done[0]}'); the pack and "
                            "plan are drafts")
        hit = MONEY.search(text)
        if hit:
            problems.append(f"the {label} mentions money ('{hit.group()}'); hours are capacity, "
                            "not cash")
        if any(ch in text for ch in DASHES):
            problems.append(f"the {label} contains an em or en dash; use a spaced hyphen ( - )")
        for fn, words in _function_phrases(text):
            st = status.get(fn, "")
            if RISE.search(words) and st in ("Stalling", "Watch", "Below target"):
                problems.append(f"the {label} describes {fn} as rising or ahead ('{words}'), but its "
                                f"status is {st}")
            if FALL.search(words) and st in ("Leading", "On target"):
                problems.append(f"the {label} describes {fn} as falling or behind ('{words}'), but "
                                f"its status is {st}")
    return problems


def check_pack(text, run, dec):
    """Every check on the finished text. Returns (problems, figures checked)."""
    problems = []
    for heading in ("## Headline", "## Decisions needed this week", "## Adoption", "## Value",
                    "## Risks and overdue conditions", "## Proposed intervention", "## How sure are we",
                    "## Sources"):
        if heading not in text:
            problems.append(f"missing section '{heading}'")
    if any(ch in text for ch in DASHES):
        problems.append("contains an em or en dash; use a spaced hyphen ( - )")
    n = _words(text)
    if n > MAX_WORDS:
        problems.append(f"{n} words; one page is at most {MAX_WORDS}")
    found = numbers_in(text)
    unmatched = sorted(found - allowed_numbers(run, dec))
    if unmatched:
        problems.append("figures not found in the specialists' output (provenance check): "
                        + ", ".join(str(x) for x in unmatched))
    return problems, len(found)


def build(run_id, narrative_path, project_dir=PROJECT_DIR):
    """Build the pack text and check it. Returns a dictionary; writes nothing
    except the draft preview file."""
    project_dir = Path(project_dir)
    run = load_run(run_id, project_dir)
    narr, raw = read_narrative(narrative_path)
    dec = decisions(run, project_dir)
    plan = dec["plan"]
    ch = run["sections"].get("change", {}).get("data") or {}
    if plan:
        plan_status = (f"{plan['item_ref']} submitted for A3 ({plan['approval_id']}, "
                       f"{plan['approver_name']}); status {plan['status']}. Messages stay Draft "
                       "until A4")
    elif ch.get("pack_id"):
        plan_status = (f"{NOT_AVAILABLE} - no plan has been submitted from {ch['pack_id']}")
    else:
        plan_status = NOT_AVAILABLE
    text = render(run, narr, dec, plan_status)
    problems = check_narrative(narr, run)
    pack_problems, figures = check_pack(text, run, dec)
    problems += pack_problems
    if ch.get("pack_id") and not plan:
        problems.append("warning: no intervention plan has been submitted for the top issue "
                        f"(evidence pack {ch['pack_id']}); the pack will say it is not available")
    folder = project_dir / DRAFT_DIR
    folder.mkdir(parents=True, exist_ok=True)
    draft = folder / f"{run_id}-draft.md"
    draft.write_text(text, encoding="utf-8")
    return {"run": run, "text": text, "problems": problems, "figures_checked": figures,
            "decisions": dec, "narrative_raw": raw, "draft": draft}


def blocking(problems):
    return [p for p in problems if not p.startswith("warning:")]


# ---------------------------------------------------------------------------
# 5. pack submit (raises A5)
# ---------------------------------------------------------------------------

def submit(run_id, narrative_path, project_dir=PROJECT_DIR, request="Prepare this week's steering pack",
           now=None):
    project_dir = Path(project_dir)
    out = build(run_id, narrative_path, project_dir)
    if blocking(out["problems"]):
        raise PackError("The pack failed its checks, so nothing was submitted:\n  - "
                        + "\n  - ".join(blocking(out["problems"])))
    if not _still_current(out["run"], project_dir):
        raise PackError("The data, settings, routing or instructions have changed since this run. "
                        "Run 'pack start' again.")
    paths = _paths(project_dir)
    ok, message = decision_log.verify_chain(decision_log.ensure_log(paths["log"]))
    if not ok:
        raise PackError("The Decision Log fails verification, so nothing was written. " + message)
    check_writable([paths["approvals"], paths["log"]])
    approvals = read_rows(paths["approvals"])
    for a in approvals:
        if a["approval_type"] == "A5" and a["status"] == "Pending" and _run_of(a, project_dir) == run_id:
            raise PackError(f"{a['item_ref']} from this run is already waiting for A5 "
                            f"({a['approval_id']}). Nothing was written.")
    sp_id = next_id([{"r": a["item_ref"]} for a in approvals if a["item_ref"].startswith("SP-")],
                    "r", "SP-", 4)
    frozen = project_dir / FROZEN_DIR / f"{sp_id}.md"
    if frozen.exists():
        raise PackError(f"{frozen.name} already exists; nothing was written.")
    approvers = _config(project_dir).get("approvers", {})
    role = "Programme lead"
    now = now or decision_log.utc_now()
    text = out["text"].replace("# Steering pack (DRAFT)", f"# Steering pack {sp_id} (DRAFT)", 1)
    frozen.parent.mkdir(parents=True, exist_ok=True)
    frozen.write_text(text, encoding="utf-8")
    fp = file_fingerprint(frozen)
    row = {"approval_id": next_id(approvals, "approval_id", "APR-", 4), "created": now,
           "approval_type": "A5", "item_ref": sp_id, "item_file": (FROZEN_DIR / frozen.name).as_posix(),
           "requested_by": AGENT, "approver_role": role, "approver_name": approvers.get(role, ""),
           "status": "Pending", "item_status": "Draft", "decided_at": "", "reason": ""}
    write_rows(paths["approvals"], approvals + [row])
    decision_log.append_entry(
        request=request, agent=AGENT, entry_type="Recommendation", human_decision="Pending",
        item_ref=sp_id,
        recommendation=(f"Steering pack {sp_id} drafted from {run_id}: "
                        f"{len(out['decisions']['needed'])} decisions needed, "
                        f"{len(out['decisions']['also_pending'])} also pending. Approval "
                        f"{row['approval_id']} (A5) to {row['approver_name']}, {role}."),
        evidence=(f"pack fingerprint: {fp}; run: {run_id}; narrative fingerprint: "
                  f"{_sha(out['narrative_raw'])[:16]}; provenance check: {out['figures_checked']} "
                  "figures, 0 unmatched"),
        path=paths["log"], timestamp=now, project_dir=project_dir)
    return {"sp_id": sp_id, "file": frozen, "fingerprint": fp, "approval_id": row["approval_id"],
            "approver": row["approver_name"], "warnings": [p for p in out["problems"] if p not in
                                                         blocking(out["problems"])]}


def _submission_row(sp_id, project_dir):
    for r in decision_log.read_log(_paths(project_dir)["log"]):
        if r["agent"] == AGENT and r["entry_type"] == "Recommendation" and r["item_ref"] == sp_id:
            m = re.match(r"pack fingerprint: ([0-9a-f]{64}); run: (RUN-[0-9a-f]{12});", r["evidence"])
            if m:
                return m.group(1), m.group(2)
    return None, None


def _run_of(apr, project_dir):
    return _submission_row(apr["item_ref"], project_dir)[1]


def pack_problems(apr, project_dir):
    """Why the frozen pack behind an A5 cannot be trusted (empty if fine)."""
    fp, run_id = _submission_row(apr["item_ref"], project_dir)
    if fp is None:
        return [f"{apr['item_ref']}: no submission row in the Decision Log"], None
    if apr["item_file"] != (FROZEN_DIR / f"{apr['item_ref']}.md").as_posix():
        return [f"{apr['approval_id']}: item_file does not point at {apr['item_ref']}.md"], None
    path = Path(project_dir) / apr["item_file"]
    if not path.exists():
        return [f"{apr['item_ref']}: {apr['item_file']} is missing"], None
    if file_fingerprint(path) != fp:
        return [f"{apr['item_ref']}: the pack file has changed since it was submitted"], None
    try:
        run = load_run(run_id, project_dir)
    except PackError as e:
        return [str(e)], None
    return [], run


def figure_sources(text):
    """Figures the approver can check, each with the command that shows its
    source: (what, value as printed in the pack, command and where to look)."""
    out = []
    m = re.search(r"\| (\w[\w ]*?) \| ([0-9.]+) \| [+\-0-9.]+ \| Stalling", text)
    if m:
        out.append((f"{m.group(1)} weekly active rate (%)", m.group(2),
                    f"python tower.py adoption  (the {m.group(1)} row)"))
    m = re.search(r"Verified net hours: ([0-9,]+)", text)
    if m:
        out.append(("verified net hours", m.group(1), "python tower.py value-risk  (verified net hours)"))
    m = re.search(r"Not counted: (UC-[0-9]+) [^,]+, ([0-9,]+) claimed", text)
    if m:
        out.append((f"{m.group(1)} claimed hours not counted", m.group(2),
                    "python tower.py value-risk  (unverified claims)"))
    m = re.search(r"- (C-[0-9]+) \([^)]*\): [^;]+; due [0-9-]+, ([0-9]+) days overdue", text)
    if m:
        out.append((f"days {m.group(1)} is overdue", m.group(2),
                    "python tower.py value-risk  (overdue conditions)"))
    return out


def figure_to_check(apr, text):
    """Which figure the approver must check, rotating each week by the pack
    number so the same one is not checked every time (judgement call)."""
    figures = figure_sources(text)
    if not figures:
        return None
    n = int(re.sub(r"[^0-9]", "", apr["item_ref"]) or 1)
    return figures[(n - 1) % len(figures)]


MISMATCH = re.compile(r"\b(not|didn'?t|doesn'?t|does not|did not|no)\s+match|mismatch|wrong|"
                      r"differ\w*|incorrect|\boff\b|error|not the same|inaccurate|out of date", re.I)


def pack_card(apr, project_dir=PROJECT_DIR):
    """A5 card. The check comes first, then the evidence, then the pack (R13.5)."""
    problems, run = pack_problems(apr, project_dir)
    out = [f"APPROVAL {apr['approval_id']} - A5 steering pack - status {apr['status']}",
           f"Decides: {apr['approver_name']} ({apr['approver_role']})",
           f"Item: {apr['item_ref']} ({apr['item_file']}), item status {apr['item_status']}", ""]
    if problems:
        return "\n".join(out + ["WARNING: " + " ".join(problems), "Do not approve."])
    if not _still_current(run, project_dir):
        out += ["WARNING: the data or settings have changed since this pack was built, so its "
                "figures may be out of date. Reject it and run 'pack start' again.", ""]
    text = (Path(project_dir) / apr["item_file"]).read_text(encoding="utf-8")
    fig = figure_to_check(apr, text)
    out += ["1. CHECK ONE FIGURE FIRST, IN ITS SOURCE (required to approve)"]
    if fig:
        out += [f"   Run: {fig[2]}",
                f"   Then type the {fig[0]} that the source shows, as --checked \"...\".",
                "   If it differs from the pack, reject the pack instead."]
    else:
        out.append("   No checkable figure was found in this pack. Reject it.")
    out += ["", "2. WHAT YOU ARE APPROVING",
            "   The pack as a whole, for sharing with the steering group. Approving it does not",
            "   approve any decision listed in it: each has its own approval and approver.",
            "   Check for yourself (the automatic checks catch listed patterns only):",
            "   [ ] the headline matches the tables beneath it",
            "   [ ] no cause is stated as fact; no money or savings claims",
            "   [ ] nothing is described as sent, approved or agreed", "",
            "3. THE PACK (frozen when submitted; its fingerprint is in the Decision Log)", "", text,
            "To decide (the approver runs this; the reason and the check are in your own words):",
            f'   python tower.py decide {apr["approval_id"]} --decision approve|reject '
            f'--approver "{apr["approver_name"]}" --checked "the figure you saw in the source" '
            '--reason "..."']
    return "\n".join(out)


def decide_pack(apr, approvals, decision, approver, reason, checked, paths, project_dir, now,
                approvers):
    """Apply the programme lead's decision on A5. The caller has checked the
    approval is pending, the approver is the named person and the reason is
    long enough. Raises PackError (nothing written) on failure."""
    problems, run = pack_problems(apr, project_dir)
    if problems:
        raise PackError(" ".join(problems) + " Nothing was recorded.")
    text = (Path(project_dir) / apr["item_file"]).read_text(encoding="utf-8")
    checked = " ".join((checked or "").split())
    approve = decision == "approve"
    if approve:
        fig = figure_to_check(apr, text)
        if fig is None:
            raise PackError("No checkable figure was found in this pack, so it cannot be approved.")
        if not checked:
            raise PackError(f"To approve A5, first answer the check question with --checked: run "
                            f"{fig[2]} and type the {fig[0]} it shows.")
        if MISMATCH.search(checked):
            raise PackError("Your check says the figure did not match, so the pack cannot be "
                            "approved. Reject it with that reason, and the pack will be rebuilt.")
        expected = numbers_in(fig[1])
        given = numbers_in(checked)
        if given != expected:
            raise PackError(f"The --checked answer must be the {fig[0]} shown by {fig[2]}, and "
                            "nothing else. Yours does not match the pack. If the source really "
                            "shows a different value, reject the pack.")
        if not _still_current(run, project_dir):
            raise PackError("The data or settings have changed since this pack was built. Reject "
                            "it and run 'pack start' again.")
    apr.update(status="Approved" if approve else "Rejected", decided_at=now, reason=safe(reason),
               item_status="Approved" if approve else "Rejected")
    change = (f"{apr['item_ref']} " + ("Approved: it can now be shared by a person, outside the "
                                       "system" if approve else "Rejected"))
    log_row = dict(request=f"Decision on {apr['approval_id']} (A5) for {apr['item_ref']}",
                   agent=decision_log.DECISION_WRITER, entry_type="Decision",
                   human_decision="Approved" if approve else "Rejected", item_ref=apr["approval_id"],
                   recommendation="A5 steering pack", reason=reason, approver=approver,
                   evidence=change + (f"; approver's check: {checked}" if checked else
                                      "; approver's check: none given (rejected)"))
    probe = {c: "" for c in decision_log.COLUMNS}
    probe.update({k: safe(v) for k, v in log_row.items()})
    log_rows = decision_log.read_log(paths["log"])
    issues = decision_log.check_entry(probe, {r["log_id"] for r in log_rows}, set(approvers.values()))
    if issues:
        raise PackError("Decision refused: " + "; ".join(issues))
    write_rows(paths["approvals"], approvals)
    decision_log.append_entry(**log_row, path=paths["log"], timestamp=now, project_dir=project_dir)
    return [change]


# ---------------------------------------------------------------------------
# 6. What needs my decision? (route R2)
# ---------------------------------------------------------------------------

def decisions_list(project_dir=PROJECT_DIR):
    """Pending approvals, oldest first, then items a person should raise (A6, A7)."""
    from core import approvals as approvals_mod, value_risk
    lines = ["WHAT NEEDS A DECISION - synthetic data", "", "Waiting for a decision (oldest first):"]
    rows = approvals_mod.pending(project_dir)
    lines += [f"  {a['approval_id']}  {a['created']}  {a['approval_type']}  {a['item_ref']:<9} "
              f"{a['approver_name']} ({a['approver_role']})" for a in rows] or ["  nothing"]
    lines += ["", "Flagged by Value and Risk for a person to raise (the agent never raises these):"]
    try:
        r = value_risk.build_report(project_dir)
        flagged = [f"  {c['condition_id']} ({c['use_case_id']}) {c['days_overdue']} days overdue - "
                   f"{g['owner_role']} to complete it, then a person raises A7"
                   for g in r["overdue_conditions"] for c in g["conditions"]]
        flagged += [f"  {e['use_case_id']} {e['claimed_hours']} claimed hours unverified ({e['reason']}) - "
                    "measure a baseline, then a person raises A6"
                    for e in r["benefits"]["unverified_claims"]]
        lines += flagged or ["  nothing"]
    except Exception as e:                       # report, never guess
        lines.append(f"  {NOT_AVAILABLE}: {e}")
    lines += ["", "To see an approval card: python tower.py show APR-nnnn"]
    return "\n".join(lines)
