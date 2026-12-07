"""
The Investigator wave and the join (T37; design spec 3.1, 4.2, 5.1, F25, F28).

run_wave   runs the planned investigations in parallel with the unchanged
           runtime.run_many (at most budget.max_at_once at a time). Each run has
           its own client, conversation, fact ledger, trace folder and time
           limit. A fault in one run never stops the others. A run that ended
           failed or timed_out is tried once more after the wave, one at a time.
           Only complete and insufficient_data are usable; anything else is
           shown as "Not available this week" by the pack.
join       code only, no model. A figure disagreement (one fact key, two
           values) is listed with both values and sets hold, which stops A5
           until the owner records the cause. An interpretation disagreement is
           listed with both sides in slot order. Code never picks a side.
           (Amended after gate 2: a different leading factor counts only between
           runs that answer the same question; "supported" against
           "not_supported" for one factor and subject is caught for any runs.)
log_rows   writes the Decision Log rows on the coordinator thread only, after
           the wave and its retries, in menu order (never finish order).

No worker thread writes the Decision Log, approvals.csv or any shared file.
Outcomes are plain data, so they save to JSON and tests can build them by hand.

Standard-library Python only.
"""

import threading
import time
from pathlib import Path

from core import decision_log, investigation, runtime, trace

AGENT = "Chief of Staff"
USABLE = ("complete", "insufficient_data")
RETRY_STATUSES = ("failed", "timed_out")
NOT_RETRIED = ("blocked", "incomplete", "budget_stopped")   # the same limits would stop them again
NOT_LAUNCHED = "not_launched"
PACK_BUDGET = "pack_budget"
SPEND_CAP = "spend_cap_earlier_in_wave"
COMPARE_SOURCE = "compare (Python arithmetic)"   # tools/investigator.py: measure names run-local ids
NOT_AVAILABLE = "Not available this week"
LIVE_SUPPORT = ("supported", "mixed")
KIND_A = "different leading factor"                              # same question only
KIND_B = "evidence for one is against another"
KIND_C = "supported in one run, not supported in another"
LOG_CHOICE_CHARS = 120
LOG_REASON_CHARS = 200


class WaveError(Exception):
    pass


# --------------------------------------------------------------------------- the wave

class _JobResult:
    """What one job hands back through run_many (which only looks at stop_pack)."""

    def __init__(self, attempt, payload=None, stop_pack=False):
        self.attempt = attempt
        self.payload = payload
        self.stop_pack = stop_pack


def _attempt(role, retry, **kw):
    base = {"role": role, "run_id": "", "status": "failed", "stop_reason": "", "error_type": "",
            "steps": 0, "tokens_in": 0, "tokens_out": 0, "seconds": 0, "retry": retry, "trace": ""}
    base.update(kw)
    return base


def _payload(out):
    ledger = out.get("ledger")
    facts = out["facts"] if "facts" in out else (list(ledger.facts.values()) if ledger else [])
    insufficient = out["insufficient"] if "insufficient" in out else (ledger.insufficient if ledger else [])
    return {"status": out.get("status", "failed"), "problems": list(out.get("problems") or []),
            "report": out.get("report"), "facts": [dict(f) for f in facts],
            "insufficient": [list(x) for x in insufficient],
            "markdown": out.get("markdown") or "", "question": out.get("question")}


def role_for(slot, retry_number=0):
    if not retry_number:
        return f"investigator_{slot}"
    return f"investigator_{slot}_retry" + ("" if retry_number == 1 else str(retry_number))


def run_wave(runs, *, clients, project_dir, data_root, parent_run_id, budget, investigate_fn=None,
             sleep=time.sleep, run_options=None):
    """Run the planned investigations. Returns one outcome per run, in slot order.

    clients       anything with .get(role); roles are investigator_<slot> and
                  investigator_<slot>_retry
    run_options   extra keywords for every investigate_fn call: a dict, or a function of
                  the role that returns a dict (a clock in tests; run ids in a replay)
    investigate_fn  default core.investigation.investigate. A stand-in returns a dict with
                  status, problems, report, markdown and either a ledger or facts and
                  insufficient; "run" (a RunResult) is optional.
    """
    project_dir, data_root = Path(project_dir), Path(data_root or project_dir)
    if investigate_fn is None:
        investigate_fn = investigation.investigate
    runs = sorted(runs, key=lambda r: r["slot"])
    if len(runs) > budget.max_runs:
        raise WaveError(f"{len(runs)} runs were planned but the budget allows {budget.max_runs}; "
                        "nothing was launched.")
    if len({r["slot"] for r in runs}) != len(runs):
        raise WaveError("two planned runs share a slot; nothing was launched.")
    spec = runtime.load_config_v2(project_dir)["agents"]["investigator"]
    cap, max_seconds = int(spec["max_tokens"]), spec["max_seconds"]
    gauge = {"now": 0}
    gauge_lock = threading.Lock()

    def options(role):
        return dict(run_options(role) if callable(run_options) else (run_options or {}))

    def make_job(run, role, retry):
        def job():
            if not budget.reserve(cap):
                why = SPEND_CAP if budget.stopped else PACK_BUDGET
                return _JobResult(_attempt(role, retry, stop_reason=NOT_LAUNCHED, error_type=why))
            used = 0
            try:
                with gauge_lock:
                    gauge["now"] += 1
                    budget.observe(gauge["now"])
                try:
                    out = investigate_fn(run["menu_id"], dict(run["slots"]), client=clients.get(role),
                                         project_dir=project_dir, data_root=data_root,
                                         parent_run_id=parent_run_id, **options(role))
                finally:
                    with gauge_lock:
                        gauge["now"] -= 1
                res = out.get("run")
                tokens_in, tokens_out = getattr(res, "tokens_in", 0), getattr(res, "tokens_out", 0)
                used = tokens_in + tokens_out
                stop_pack = bool(getattr(res, "stop_pack", False))
                if stop_pack:
                    budget.stop()
                run_dir = getattr(res, "run_dir", None)
                attempt = _attempt(
                    role, retry, run_id=getattr(res, "run_id", "") or "",
                    status=out.get("status", "failed"),
                    stop_reason=getattr(res, "stop_reason", "") or "",
                    error_type=getattr(res, "error_type", "") or "",
                    steps=getattr(res, "steps", 0), tokens_in=tokens_in, tokens_out=tokens_out,
                    seconds=getattr(res, "seconds", 0),
                    trace=trace.log_reference(Path(run_dir)) if run_dir else "")
                return _JobResult(attempt, _payload(out), stop_pack)
            finally:
                budget.settle(cap, used)
        return job

    def read(result, role, retry):
        """A job's result, or what run_many made of a job that raised or never started."""
        if isinstance(result, _JobResult):
            return result.attempt, result.payload
        return _attempt(role, retry, status=getattr(result, "status", "failed") or "failed",
                        stop_reason=getattr(result, "stop_reason", "") or "crash",
                        error_type=getattr(result, "error_type", "") or ""), None

    results = runtime.run_many([make_job(r, role_for(r["slot"]), False) for r in runs],
                               max_workers=budget.max_at_once, stagger_seconds=budget.stagger,
                               sleep=sleep)
    outcomes, retry_rows = [], []
    for run, result in zip(runs, results):
        attempt, payload = read(result, role_for(run["slot"]), False)
        outcomes.append({"run": run, "attempts": [attempt], "payload": payload, "retry_skipped": ""})
        if attempt["stop_reason"] != NOT_LAUNCHED:
            budget.add_row(attempt["role"], attempt, max_seconds=max_seconds)

    # Later retry (spec 4.2): after the wave, in slot order, one at a time. It uses no slot.
    for n in range(1, budget.retries + 1):
        for o in outcomes:
            last = o["attempts"][-1]
            if (last["status"] not in RETRY_STATUSES or last["stop_reason"] == NOT_LAUNCHED
                    or o["retry_skipped"]):
                continue
            if budget.stopped:
                o["retry_skipped"] = SPEND_CAP
                continue
            role = role_for(o["run"]["slot"], n)
            result = runtime.run_many([make_job(o["run"], role, True)], max_workers=1,
                                      stagger_seconds=0, sleep=sleep)[0]
            attempt, payload = read(result, role, True)
            if attempt["stop_reason"] == NOT_LAUNCHED:
                o["retry_skipped"] = attempt["error_type"]
                continue
            o["attempts"].append(attempt)
            o["payload"] = payload
            retry_rows.append((role, attempt))
    for role, attempt in retry_rows:
        budget.add_row(role, attempt, max_seconds=max_seconds)

    out = []
    for o in outcomes:
        run, last, p = o["run"], o["attempts"][-1], o["payload"] or {}
        status = last["status"] if last["status"] in runtime.STATUSES else "failed"
        problems = list(p.get("problems") or [])
        out.append({
            "slot": run["slot"], "menu_id": run["menu_id"], "slots": dict(run["slots"]),
            "question": run.get("question") or ((p.get("question") or {}).get("question", "")),
            "chosen_by": run.get("chosen_by", ""), "reason": run.get("reason", ""),
            "status": status, "usable": status in USABLE, "run_id": last["run_id"],
            "attempts": o["attempts"], "retry_skipped": o["retry_skipped"],
            "problems": problems, "report": p.get("report"), "facts": p.get("facts") or [],
            "insufficient": p.get("insufficient") or [], "markdown": p.get("markdown") or ""})
    return out


# --------------------------------------------------------------------------- the log rows

def run_label(run):
    """"M4 UC-004" - the menu item and its slot values, in slot-name order."""
    return " ".join([run["menu_id"]] + [str(run["slots"][k]) for k in sorted(run["slots"])])


def menu_order(run):
    return (run["menu_id"], [(k, str(run["slots"][k])) for k in sorted(run["slots"])])


def log_rows(plan, outcomes, *, project_dir, request, versions, pack_run_id):
    """Write the wave's Decision Log rows: one Recommendation row for the plan (who chose
    each run and why, and every dropped choice), then one Routing row per run in menu order.
    Coordinator thread only. Returns the rows written."""
    if threading.current_thread() is not threading.main_thread():
        raise WaveError("Decision Log rows are written by the coordinator thread only.")
    project_dir = Path(project_dir)
    names = runtime.blocked_names(project_dir)
    clean = lambda text, n: trace.redact(" ".join(str(text).split()), names)[:n]
    path = project_dir / "data" / "decision_log.csv"
    chosen = "; ".join(
        f"slot {r['slot']} {run_label(r)} ({r['chosen_by']}: {clean(r.get('reason', ''), LOG_REASON_CHARS)})"
        for r in plan["runs"]) or "none"
    dropped = "; ".join(f"{clean(d['choice'], LOG_CHOICE_CHARS)} - {d['reason']}"
                        for d in plan.get("dropped") or [])
    text = f"Investigations this week: {chosen}."
    if dropped:
        text += f" Dropped by code: {dropped}."
    if plan.get("problem"):
        text += f" Planning call: {clean(plan['problem'], LOG_REASON_CHARS)}."
    rows = [decision_log.append_entry(
        request=request, agent=AGENT, entry_type="Recommendation", human_decision="Pending",
        item_ref=pack_run_id, recommendation=text,
        evidence=(f"pack-v2 run: {pack_run_id}; planning run: {plan.get('run_id') or 'none'} "
                  f"({plan.get('model_status', '')}); runs: {len(plan['runs'])}; "
                  f"dropped: {len(plan.get('dropped') or [])}; {versions}"),
        path=path, project_dir=project_dir)]
    for o in sorted(outcomes, key=menu_order):
        label = run_label(o)
        result = o["status"] if o["usable"] else f"{NOT_AVAILABLE} ({o['status']})"
        traces = ", ".join((a["trace"] or (f"run:{a['run_id']}" if a["run_id"] else
                                           f"{a['role']}: {a['stop_reason'] or 'no run'}"))
                           + (" (retry)" if a["retry"] else "") for a in o["attempts"])
        rows.append(decision_log.append_entry(
            request=request, agent=AGENT, entry_type="Routing", human_decision="n/a",
            item_ref=pack_run_id, recommendation=f"{label}: {result}",
            evidence=(f"pack-v2 run: {pack_run_id}; slot {o['slot']}; chosen by {o['chosen_by']}; "
                      f"{traces}; {versions}"),
            path=path, project_dir=project_dir))
    return rows


# --------------------------------------------------------------------------- the join

def fact_key(fact):
    """What a figure is a figure of. Measured on the week 26 data with every tool and
    argument (tests/test_wave.py): no key ever carries two values on one snapshot."""
    return (fact["measure"], fact["group"], fact["period"])


def _facts_by_id(outcome):
    return {f["id"]: f for f in outcome.get("facts") or []}


def _insert(text, facts):
    return investigation.FACT_RX.sub(
        lambda m: investigation._show(facts[m.group(1)]) if m.group(1) in facts else m.group(0),
        text or "")


def _hypotheses(outcome):
    return [h for h in ((outcome.get("report") or {}).get("hypotheses") or []) if isinstance(h, dict)]


def leading(outcome):
    """The first hypothesis the Investigator listed as supported or mixed (its own rank)."""
    return next((h for h in _hypotheses(outcome) if h.get("support") in LIVE_SUPPORT), None)


def _keys(ids, facts):
    return {fact_key(facts[i]) for i in ids or [] if i in facts
            and facts[i].get("source") != COMPARE_SOURCE}


def _side(outcome, h):
    return {"slot": outcome["slot"], "run_id": outcome.get("run_id", ""),
            "menu_id": outcome["menu_id"], "factor": h.get("factor"), "about": h.get("about"),
            "support": h.get("support"),
            "statement": _insert(h.get("statement", ""), _facts_by_id(outcome))}


def _why(outcome):
    last = (outcome.get("attempts") or [{}])[-1]
    detail = ((outcome.get("problems") or [None])[0] or last.get("error_type")
              or last.get("stop_reason") or "")
    return outcome["status"] + (f": {detail}" if detail else "")


def _figure_conflicts(usable):
    seen = {}
    for o in usable:
        for f in o.get("facts") or []:
            if f.get("source") == COMPARE_SOURCE:
                continue
            entry = {"slot": o["slot"], "run_id": o.get("run_id", ""), "value": f["value"],
                     "unit": f["unit"]}
            listed = seen.setdefault(fact_key(f), [])
            if entry not in listed:
                listed.append(entry)
    conflicts = []
    for key in sorted(seen, key=lambda k: tuple(map(str, k))):
        values = seen[key]
        distinct = []
        for v in values:
            if (v["value"], v["unit"]) not in distinct:
                distinct.append((v["value"], v["unit"]))
        if len(distinct) >= 2:
            conflicts.append({"measure": key[0], "group": key[1], "period": key[2], "values": values})
    return conflicts


def question_key(run):
    """Two runs answer the same question when the menu item and every slot value are equal."""
    return (run["menu_id"], tuple((k, str(run["slots"][k])) for k in sorted(run["slots"])))


def _interpretation_conflicts(complete):
    """Rule A: runs that answer the SAME question (menu item and slot values) lead with a
    different factor for the same subject. Runs that answer different questions are expected
    to lead with different factors (M3 can only lead with capability), so that is not a
    disagreement. Rule C: one run marks a factor for a subject supported and another marks
    the same factor for the same subject not_supported, whatever the question. Rule B: the
    evidence for one is the evidence against the other. Code never picks a side."""
    conflicts = []
    groups = {}
    for o in complete:
        h = leading(o)
        if h is not None:
            groups.setdefault((question_key(o), h.get("about")), []).append((o, h))
    for key in sorted(groups, key=str):
        sides = groups[key]
        if len({h.get("factor") for _, h in sides}) >= 2:
            conflicts.append({"kind": KIND_A, "about": key[1],
                              "sides": [_side(o, h) for o, h in sides]})
    for i, a in enumerate(complete):
        for b in complete[i + 1:]:
            fa, fb = _facts_by_id(a), _facts_by_id(b)
            for ha in _hypotheses(a):
                for hb in _hypotheses(b):
                    if (ha.get("factor"), ha.get("about")) != (hb.get("factor"), hb.get("about")):
                        continue
                    shared = ((_keys(ha.get("evidence_for"), fa) & _keys(hb.get("evidence_against"), fb))
                              | (_keys(ha.get("evidence_against"), fa) & _keys(hb.get("evidence_for"), fb)))
                    opposed = {ha.get("support"), hb.get("support")} == {"supported", "not_supported"}
                    if not (shared or opposed):
                        continue
                    conflict = {"kind": KIND_C if opposed else KIND_B, "about": ha.get("about"),
                                "factor": ha.get("factor"), "sides": [_side(a, ha), _side(b, hb)]}
                    if shared:
                        conflict["shared_facts"] = [
                            {"measure": k[0], "group": k[1], "period": k[2]}
                            for k in sorted(shared, key=lambda k: tuple(map(str, k)))]
                    conflicts.append(conflict)
    return conflicts


def _top_finding(outcomes):
    first = next((o for o in outcomes if o["slot"] == 1), None)
    if first is None:
        return None
    if not first["usable"]:
        return {"slot": 1, "status": first["status"]}
    h = leading(first)
    base = {"slot": 1, "run_id": first.get("run_id", ""), "status": first["status"]}
    if h is None:
        return dict(base, no_finding_reason=_insert(
            (first.get("report") or {}).get("no_finding_reason") or "", _facts_by_id(first)))
    facts = _facts_by_id(first)
    cited = lambda ids: next((dict(facts[i]) for i in ids or [] if i in facts), None)
    ids = (list(h.get("evidence_for") or []) + list(h.get("evidence_against") or [])
           + investigation.FACT_RX.findall(h.get("statement") or "")
           + investigation.FACT_RX.findall(h.get("would_settle") or ""))
    return dict(base, factor=h.get("factor"), about=h.get("about"), support=h.get("support"),
                statement=_insert(h.get("statement", ""), facts),
                evidence_for=cited(h.get("evidence_for")),          # the first the Investigator listed
                evidence_against=cited(h.get("evidence_against")),
                would_settle=_insert(h.get("would_settle", ""), facts),
                fact_ids=list(dict.fromkeys(i for i in ids if i in facts)))


def join(outcomes):
    """Put the wave's outcomes side by side. No model, and no choice between sides."""
    outcomes = sorted(outcomes, key=lambda o: o["slot"])
    usable = [o for o in outcomes if o["usable"]]
    complete = [o for o in usable if o["status"] == "complete"]
    figure = _figure_conflicts(usable)
    return {"usable": [o["slot"] for o in usable],
            "not_available": [{"slot": o["slot"], "menu_id": o["menu_id"], "slots": dict(o["slots"]),
                               "question": o.get("question", ""), "status": o["status"],
                               "why": _why(o)} for o in outcomes if not o["usable"]],
            "figure_conflicts": figure,
            "interpretation_conflicts": _interpretation_conflicts(complete),
            "top_finding": _top_finding(outcomes),
            "hold": bool(figure)}


# --------------------------------------------------------------------------- Reviewer evidence

def investigation_evidence(outcomes):
    """The Investigator part of the pack Reviewer's evidence (contract section 7, step 8):
    for each run its status and, when usable, every hypothesis with the facts it cites
    (for and against), so the Reviewer can check each displayed figure and can see
    counter-evidence the page left out. The rest of each ledger is not sent."""
    out = []
    for o in sorted(outcomes, key=lambda o: o["slot"]):
        item = {"slot": o["slot"], "menu_id": o["menu_id"], "slots": dict(o["slots"]),
                "question": o.get("question", ""), "chosen_by": o.get("chosen_by", ""),
                "status": o["status"], "usable": o["usable"], "run_id": o.get("run_id", "")}
        if o["usable"]:
            report, facts = o.get("report") or {}, _facts_by_id(o)
            cited = []
            for h in _hypotheses(o):
                cited += (list(h.get("evidence_for") or []) + list(h.get("evidence_against") or [])
                          + investigation.FACT_RX.findall(h.get("statement") or "")
                          + investigation.FACT_RX.findall(h.get("would_settle") or ""))
            item.update(
                hypotheses=[{k: h.get(k) for k in investigation.HYPOTHESIS_KEYS} for h in _hypotheses(o)],
                no_finding_reason=report.get("no_finding_reason") or "",
                not_checked=list(report.get("not_checked") or []),
                insufficient=[list(x) for x in o.get("insufficient") or []],
                facts_cited=[{k: facts[i].get(k) for k in ("id", "measure", "group", "period",
                                                            "value", "unit", "source")}
                             for i in dict.fromkeys(cited) if i in facts])
        out.append(item)
    return out
