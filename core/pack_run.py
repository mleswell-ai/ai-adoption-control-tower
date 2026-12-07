"""
The whole v2 steering pack run (T37, contract sections 0, 7, 8 and 9).

  run_pack      gates, the deterministic base (unchanged pack.start), flags, the one
                planning call, the Investigator wave and join, follow-up checks, the
                Change and Enablement stage (unchanged review_submit), the pack draft
                and Reviewer (unchanged review_loop), then submit or hold.
  submit        raise A5 for a finished pack (no model call). Mirrors v1 pack.submit in
                what it writes, so `show`, `decide` and the checkable figure work as before.
  card          the A5 card, with the Reviewer's findings above it when review failed.
  replay_pack   re-run every model stage from saved responses; the plan stage is taken
                from the saved record (limit L4).
  cost_summary  the saved cost table of one pack run.

Everything on the page is written by code (core/pack_v2.py) except one steer sentence.
Only the coordinator thread writes the Decision Log or approvals. A model stage that
fails is reported as failed; the pack still builds.

Standard-library Python only.
"""

import copy
import hashlib
import json
import re
import tempfile
import threading
import time
from datetime import date, datetime, timezone
from pathlib import Path

from core import (approvals, decision_log, follow_up, incident, investigation, pack, pack_v2,
                  review_loop, review_submit, reviewer, router_v2, runtime, trace, wave)
from core import flags as flags_mod
from core import plan as plan_mod
from core.model_client import LiveClient, ModelClient, ModelError, ReplayClient, fingerprint
from core.pack import PackError
from core.registry import Registry
from core.store import check_writable, next_id, read_rows, write_rows
from tools.investigator import Data

PROJECT_DIR = runtime.PROJECT_DIR
REQUEST = "Prepare this week's steering pack"
RECORD = "pack_run.json"
EVIDENCE_TOKEN_CAP = 40000          # estimated tokens; leaves room for the prompt, draft and output
DEFAULT_CAP = 60000
TOO_LARGE = "evidence too large for the Reviewer's token limit"
PLAN_STAGE_NOTE = ("Plan stage (Change and Enablement and its Reviewer): taken from the saved record, "
                   "not re-run.")
AGENT_SESSION_NOTE = "AGENT-SESSION CHECK - not a live run; token counts are estimates"
SUBMITTABLE = ("ready", "held_figures_disagree")
PLAN_AGENT, REVIEW_AGENT, STEER_AGENT = "change_enablement", "reviewer", "chief_of_staff_steer"


# --------------------------------------------------------------------------- clients

class RoleClients:
    """.get(role) -> one ModelClient per role, made by factory(role); .roles lists those used."""

    def __init__(self, factory):
        self.factory = factory
        self.roles = []
        self._clients = {}
        self._lock = threading.Lock()

    def get(self, role):
        with self._lock:
            if role not in self._clients:
                self._clients[role] = self.factory(role)
                self.roles.append(role)
            return self._clients[role]


class _LazyClient(ModelClient):
    """Asks RoleClients for the role only when a call is really made, so a stage that is
    skipped never creates a role folder in an agent-session check."""
    name = "lazy"

    def __init__(self, clients, role):
        self.clients, self.role = clients, role

    def send(self, **kw):
        return self.clients.get(self.role).send(**kw)


class _MissingClient(ModelClient):
    name = "replay-missing"

    def __init__(self, role):
        self.role = role

    def send(self, *, agent, step, body, deadline, on_retry=None):
        raise ModelError("replay_missing", f"No saved run for role {self.role}.")


class DispatchClient(ModelClient):
    """For code that takes one client (review_submit, review_loop, the steer call). The role is
    f"{prefix}{agent}_{n}", n rising each time that agent starts step 1. The run's token cap is
    reserved in the budget before its first call and settled when the next run starts or
    close() is called. A refused reservation fails the run (error_type pack_budget)."""
    name = "dispatch"

    def __init__(self, clients, budget, prefix, config=None):
        self.clients, self.budget, self.prefix = clients, budget, prefix
        self.agents = (config or {}).get("agents") or {}
        self.counts, self.roles = {}, []          # roles: [(role, agent)] in launch order
        self.role, self._cap, self._used, self._held = None, 0, 0, False

    def _cap_for(self, agent):
        return int((self.agents.get(agent) or {}).get("max_tokens", DEFAULT_CAP))

    def close(self):
        if self._held:
            self.budget.settle(self._cap, self._used)
        self._held = False

    def send(self, *, agent, step, body, deadline, on_retry=None):
        if step == 1 or self.role is None:
            self.close()
            self.counts[agent] = self.counts.get(agent, 0) + 1
            self.role = f"{self.prefix}{agent}_{self.counts[agent]}"
            self.roles.append((self.role, agent))
            self._cap, self._used = self._cap_for(agent), 0
            if not self.budget.reserve(self._cap):
                raise ModelError("pack_budget", "The pack token budget cannot cover this run"
                                 + (" (a spend cap was seen earlier)." if self.budget.stopped else "."))
            self._held = True
        try:
            resp = self.clients.get(self.role).send(agent=agent, step=step, body=body,
                                                    deadline=deadline, on_retry=on_retry)
        except ModelError as e:
            if e.stop_pack:
                self.budget.stop()
            raise
        self._used += resp.tokens_in + resp.tokens_out
        return resp


# --------------------------------------------------------------------------- small helpers

def _canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str)


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _dump(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    return path


def _paths(project_dir):
    d = Path(project_dir) / "data"
    return {"approvals": d / "approvals.csv", "log": d / "decision_log.csv"}


def _opts(run_options):
    def get(role):
        return dict(run_options(role) if callable(run_options) else (run_options or {}))
    return get


def _utc_stamp():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")


def versions_v2(project_dir=PROJECT_DIR):
    """The v2 versions a log row records in its evidence column (open question O2): the
    config_v2 version, the routing_v2 fingerprint and one hash of the v2 instruction files."""
    project_dir = Path(project_dir)
    try:
        version = runtime.load_config_v2(project_dir).get("version", "missing")
    except runtime.RuntimeConfigError:
        version = "unreadable"
    digest = hashlib.sha256()
    for rel in ("agents/chief-of-staff/plan-instructions.md", "agents/chief-of-staff/steer-instructions.md",
                "agents/investigator/instructions.md", "agents/change-enablement/instructions_v2.md",
                "agents/reviewer/instructions.md", "agents/reviewer/rubric-pack.md",
                "agents/reviewer/rubric-plan.md", "data/investigation_menu.csv"):
        p = project_dir / rel
        digest.update(rel.encode("utf-8") + b"\x1f"
                      + (p.read_bytes().replace(b"\r\n", b"\n") if p.exists() else b"missing") + b"\x1e")
    return (f"config_v2 {version}; routing_v2 {router_v2.fingerprint(project_dir)}; "
            f"v2 instructions {digest.hexdigest()[:12]}")


def labels_origin(data_root, week):
    """"planted" if every row of derived/labels_<week>.csv carries the planted origin, "model" if
    none does, "missing" if there is no file; a mixture is recorded as planted (contract section 9)."""
    import csv
    from core import labelling
    path = Path(data_root) / "derived" / f"labels_{week}.csv"
    try:
        with path.open(encoding="utf-8-sig", newline="") as f:
            origins = [r.get("origin", "") for r in csv.DictReader(f)]
    except OSError:
        return "missing"
    if not origins:
        return "missing"
    planted = [o == labelling.PLANTED_ORIGIN for o in origins]
    return "model" if not any(planted) else "planted"


def follow_ups_due(project_dir, data_root, settings):
    """Approved A3 plans whose approval week is comparison_weeks before this week."""
    project_dir = Path(project_dir)
    data = Data(Path(data_root))
    _, starts = data.usage
    due_gap = int(settings["comparison_weeks"])
    log = decision_log.read_log(_paths(project_dir)["log"])
    out = []
    for a in read_rows(_paths(project_dir)["approvals"]):
        if a["approval_type"] != "A3" or a["status"] != "Approved" or not a["decided_at"]:
            continue
        try:
            when = date.fromisoformat(a["decided_at"][:10])
        except ValueError:
            continue
        week = max((w for w, s in starts.items() if s <= when), default=None)
        if week is None or data.latest_week - week != due_gap:
            continue
        function = next((m.group(1).strip() for r in log
                         if r["agent"] == "Change and Enablement" and r["entry_type"] == "Recommendation"
                         and r["item_ref"] == a["item_ref"]
                         for m in [re.search(r"function: ([^;]+);", r["evidence"])] if m), None)
        if not function:
            continue
        try:
            out.append(follow_up.follow_up(Path(data_root), function, week, settings))
        except (ValueError, KeyError):
            continue
    return out


def _base_run_nolog(project_dir):
    """The base run exactly as pack.start builds it, without writing a file or a log row."""
    sections, order = pack.collect(project_dir, log=False)
    body = {"sections": sections, "handler_order": order,
            "routing_fingerprint": pack.router.fingerprint(project_dir),
            "versions": decision_log.rules_version(project_dir)}
    return dict(body, run_id="RUN-" + pack._sha(pack._canon(body))[:12], card="Steering pack run",
                synthetic_data=True)


def _summary(project_dir, run_id):
    run_dir = Path(project_dir) / "runs" / run_id
    try:
        s = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
        limits = json.loads((run_dir / "run.json").read_text(encoding="utf-8")).get("limits") or {}
    except (OSError, ValueError):
        return None
    return {"run_id": run_id, "status": s.get("status", ""), "steps": s.get("steps", 0),
            "tokens_in": s.get("tokens_in", 0), "tokens_out": s.get("tokens_out", 0),
            "seconds": s.get("seconds", 0), "model": s.get("model", ""),
            "max_seconds": limits.get("max_seconds")}


def _add_row_for_run(budget, project_dir, role, run_id):
    s = _summary(project_dir, run_id) if run_id else None
    if s is not None:
        budget.add_row(role, s, max_seconds=s["max_seconds"])


def _can_reserve(budget, cap):
    if budget.stopped or not budget.reserve(cap):
        return False
    budget.settle(cap, 0)              # only a check: each run reserves its own cap when it starts
    return True


# --------------------------------------------------------------------------- Reviewer evidence

def reviewer_evidence(*, pack_run_id, week, base_run, decisions, outcomes, joined, licence,
                      follow_ups, plan_result, labels, versions=""):
    """Everything the page may show, so the frozen Reviewer can check every figure, and nothing
    the drafter wrote (contract section 0, G1). Built once before the loop and saved."""
    s = base_run["sections"]
    return {
        "synthetic_data": True, "week": week, "pack_run_id": pack_run_id,
        "base": {k: s.get(k) for k in ("adoption", "value_risk", "top_issue", "change")},
        "confidence_lines": pack.confidence_lines(base_run),
        "decisions": {"needed": decisions["needed"],
                      "also_pending_by_tier": {str(k): v for k, v in
                                               (decisions.get("also_pending_by_tier") or {}).items()}},
        "investigations": wave.investigation_evidence(outcomes),
        "join": {k: joined.get(k) for k in ("top_finding", "figure_conflicts",
                                            "interpretation_conflicts", "not_available", "hold")},
        "licence": licence, "follow_ups": follow_ups,
        "plan_result": {k: plan_result.get(k) for k in ("status", "plan_id", "approval_id", "reason")},
        "labels_origin": labels,
        "versions": {"v1": base_run.get("versions", ""), "v2": versions},
        "notes": ["Everything on the page is written by code from this evidence except the "
                  "one-sentence steer under Headline.",
                  "On the page a fact is shown as its value without the fact id; in this evidence the "
                  "same value is followed by the fact id in square brackets. Ids are local to one "
                  "Investigator run.",
                  "Code may cut an Investigator statement on the page and marks the cut; a statement "
                  "already shown under Top finding is referred to, not repeated, in the disagreement "
                  "table."]}


def _estimate(evidence):
    return len(json.dumps(evidence, indent=2, sort_keys=True, ensure_ascii=False)) / 4


def fit_evidence(evidence, joined, cap=None):
    """(evidence, estimated tokens, trimmed, too_large). Over the cap, hypotheses the page does not
    show (and the facts only they cite) are dropped and a note says so; if it is still over, the
    Reviewer is not called."""
    cap = EVIDENCE_TOKEN_CAP if cap is None else cap
    est = _estimate(evidence)
    if est <= cap:
        return evidence, est, False, False
    shown = set()
    tf = joined.get("top_finding") or {}
    if "statement" in tf:
        shown.add((tf.get("slot"), tf.get("factor"), tf.get("about")))
    for c in joined.get("interpretation_conflicts") or []:
        for side in c.get("sides") or []:
            shown.add((side.get("slot"), side.get("factor"), side.get("about")))
    ev = copy.deepcopy(evidence)
    for inv in ev["investigations"]:
        if "hypotheses" not in inv:
            continue
        keep = [h for h in inv["hypotheses"] if (inv["slot"], h.get("factor"), h.get("about")) in shown]
        ids = set()
        for h in keep:
            ids.update(h.get("evidence_for") or [])
            ids.update(h.get("evidence_against") or [])
            ids.update(investigation.FACT_RX.findall(h.get("statement") or ""))
            ids.update(investigation.FACT_RX.findall(h.get("would_settle") or ""))
        inv["hypotheses"] = keep
        inv["facts_cited"] = [f for f in inv.get("facts_cited") or [] if f.get("id") in ids]
    ev["notes"] = list(ev["notes"]) + [
        "Hypotheses that the page does not show, and the facts only they cite, were left out to fit "
        "the Reviewer's token limit."]
    est = _estimate(ev)
    return ev, est, True, est > cap


# --------------------------------------------------------------------------- draft and review

def _replay_review(evidence, draft, check_result, *, kind, client, runs_dir, model, prior_findings,
                   parent_run_id, names, config, run_id, run_dir):
    """reviewer.review with a run id, a run folder and replay=True. Same steps and same request
    as reviewer.review (which is frozen and has no replay option)."""
    names = list(names) or runtime.blocked_names(reviewer.PROJECT_DIR)
    ev, dr, prior = reviewer.redact_inputs(evidence, draft, prior_findings, names)
    check_result = trace._redact_obj(check_result, names)
    prompt = reviewer.system_prompt(kind)
    agent = runtime.Agent("reviewer", prompt, [], max_steps=1, prompt_hash=fingerprint(prompt, 12),
                          **reviewer._limits(config))
    res = runtime.run_agent(agent, reviewer.build_input(ev, dr, check_result, prior), client, Registry(),
                            runs_dir=runs_dir, model=model, parent_run_id=parent_run_id, names=names,
                            run_id=run_id, run_dir=run_dir, replay=True)
    out = {"verdict": "invalid", "findings": [], "run_id": res.run_id,
           "trace": trace.log_reference(res.run_dir), "error": ""}
    if res.status != "complete":
        out["error"] = f"Reviewer run ended {res.status} ({res.stop_reason})."
        return out
    try:
        verdict = reviewer.parse_verdict(res.final_text, dr)
    except reviewer.VerdictError as e:
        out["error"] = str(e)
        return out
    out.update(verdict=verdict["verdict"], findings=verdict["findings"],
               unsupported_claims=verdict["unsupported_claims"],
               omitted_counter_evidence=verdict["omitted_counter_evidence"])
    return out


def _steer_task(base_run, joined, decisions, feedback, names):
    tf = joined.get("top_finding") or {}
    task = {"headline_facts": pack.headline_facts(base_run),
            "top_finding": ({k: tf.get(k) for k in ("factor", "about", "support")}
                            if "statement" in tf else None),
            "decisions": [d["decision"] for d in decisions["needed"]],
            "not_available": [{"menu_id": n["menu_id"], "slots": n["slots"], "status": n["status"]}
                              for n in joined.get("not_available") or []],
            "feedback": feedback}
    return json.dumps(trace._redact_obj(task, names), sort_keys=True, ensure_ascii=False)


def _draft_and_review(*, pack_run_id, week, base_run, config, project_dir, names, budget, clients,
                      opts, decisions, outcomes, joined, follow_ups, plan_result, licence, labels,
                      log_path, replay=False, evidence_cap=None, versions=""):
    """The pack draft (one steer sentence, then code renders the page) and the Reviewer loop.
    Used by run_pack and, with replay=True, by replay_pack."""
    project_dir = Path(project_dir)
    dispatch = DispatchClient(clients, budget, "pack_", config)
    steer_agent = runtime.load_agent(STEER_AGENT, config, project_dir)
    model = config["model"]
    evidence, estimate, trimmed, too_large = fit_evidence(
        reviewer_evidence(pack_run_id=pack_run_id, week=week, base_run=base_run, decisions=decisions,
                          outcomes=outcomes, joined=joined, licence=licence, follow_ups=follow_ups,
                          plan_result=plan_result, labels=labels, versions=versions), joined, evidence_cap)
    ctxs, figures, steer_history, rounds, role_runs = {}, {}, [], [], {}
    count = {"steer": 0, "review": 0}

    def make_ctx(steer):
        return {"pack_run_id": pack_run_id, "week": week, "base_run": base_run, "decisions": decisions,
                "outcomes": outcomes, "join": joined, "follow_ups": follow_ups,
                "plan_result": {k: plan_result.get(k) for k in ("status", "plan_id", "approval_id", "reason")},
                "licence": licence, "steer": steer, "labels_origin": labels, "hold": bool(joined["hold"]),
                "versions_v2": versions}

    def run_steer(feedback):
        count["steer"] += 1
        role = f"pack_chief_of_staff_steer_{count['steer']}"
        res = runtime.run_agent(steer_agent, _steer_task(base_run, joined, decisions, feedback, names),
                                dispatch, Registry(), runs_dir=project_dir / "runs", model=model,
                                parent_run_id=pack_run_id, names=names,
                                config_version=config.get("version", ""), **opts(role))
        dispatch.close()
        budget.add_row(role, res, max_seconds=steer_agent.max_seconds)
        if res.stop_pack:
            budget.stop()
        role_runs[role] = res.run_id
        steer, why = "", ""
        if res.status == "complete":
            text = " ".join(res.final_text.split())
            problems = pack_v2.check_steer(text, base_run)
            if problems:
                why = "the steer sentence failed its checks: " + "; ".join(problems)
            else:
                steer = text
        else:
            detail = " ".join(x for x in (res.stop_reason, res.error_type) if x)
            why = f"the steer call ended {res.status}" + (f" ({detail})" if detail else "")
        steer_history.append({"role": role, "run_id": res.run_id, "status": res.status,
                              "steer": steer, "dropped_because": why})
        return steer

    def draft_fn(feedback):
        text = pack_v2.render(make_ctx(run_steer(feedback)))
        ctxs[text] = make_ctx(steer_history[-1]["steer"])
        return text

    def check_fn(text):
        problems, n = pack_v2.check_pack(text, ctxs[text])
        figures[text] = n
        return problems

    def review_fn(ev, draft, check_result, *, kind, client, runs_dir, model, prior_findings, names):
        count["review"] += 1
        role = f"pack_reviewer_{count['review']}"
        if replay:
            kw = opts(role)
            res = _replay_review(ev, draft, check_result, kind=kind, client=client, runs_dir=runs_dir,
                                 model=model, prior_findings=prior_findings, parent_run_id=pack_run_id,
                                 names=names, config=config, run_id=kw["run_id"], run_dir=kw["run_dir"])
        else:
            res = reviewer.review(ev, draft, check_result, kind=kind, client=client, runs_dir=runs_dir,
                                  model=model, prior_findings=prior_findings, parent_run_id=pack_run_id,
                                  names=names, config=config)
        dispatch.close()
        _add_row_for_run(budget, project_dir, role, res.get("run_id"))
        role_runs[role] = res.get("run_id", "")
        rounds.append({"role": role, "run_id": res.get("run_id", ""), "verdict": res.get("verdict", ""),
                       "findings": res.get("findings") or [], "error": res.get("error", "")})
        return res

    if too_large:
        text = draft_fn(None)
        problems = check_fn(text)
        result = {"status": "check_failed" if problems else "review_failed", "draft": text,
                  "rounds": 0, "drafts": 1, "verdicts": ["invalid"], "findings": [],
                  "check_problems": problems}
        review_error = TOO_LARGE
    else:
        result = review_loop.run_loop(
            evidence, draft_fn, kind="pack", check_fn=check_fn, client=dispatch,
            runs_dir=project_dir / "runs", model=model, log_path=log_path, names=names,
            review_fn=review_fn)
        review_error = next((r["error"] for r in reversed(rounds) if r["verdict"] == "invalid" and r["error"]), "")
    dispatch.close()
    text = result["draft"]
    ctx = ctxs[text]
    review = {"status": result["status"], "findings": result["findings"],
              "check_problems": result["check_problems"], "rounds": result["rounds"],
              "drafts": result["drafts"], "verdicts": result["verdicts"], "reviewer_runs": rounds,
              "error": review_error}
    return {"result": result, "review": review, "text": text, "ctx": ctx, "figures": figures.get(text, 0),
            "steer_history": steer_history, "role_runs": role_runs, "evidence_estimate": round(estimate),
            "evidence_trimmed": trimmed, "evidence_too_large": too_large}


# --------------------------------------------------------------------------- plan stage

def _plan_stage(function, *, clients, budget, config, project_dir, names):
    """Change and Enablement for the top issue, through the unchanged review_submit."""
    project_dir = Path(project_dir)
    out = {"result": {"status": "not_run", "plan_id": None, "approval_id": None, "reason": ""},
           "record_path": "", "tokens": 0, "stopped": False, "roles": {}}
    cap = int((config["agents"].get(PLAN_AGENT) or {}).get("max_tokens", DEFAULT_CAP))
    if budget.stopped:
        out["result"]["reason"] = "a spend cap was seen earlier, so the plan stage did not start"
        return out
    if not _can_reserve(budget, cap):
        out["result"]["reason"] = "the pack token budget cannot cover the plan stage"
        return out
    reviews = project_dir / review_submit.REVIEW_DIR
    before = {p.name for p in reviews.glob("unsubmitted-*.json")} if reviews.exists() else set()
    used_before = budget.used
    dispatch = DispatchClient(clients, budget, "plan_", config)
    try:
        res = review_submit.run_and_submit(function, client=dispatch, project_dir=project_dir,
                                           runs_dir=project_dir / "runs", names=names)
    except Exception as e:                       # a failed plan stage never stops the pack
        res = {"status": "submit_failed", "plan_id": None, "approval_id": None,
               "reason": f"{type(e).__name__}: {str(e)[:200]}"}
    finally:
        dispatch.close()
    out["result"] = {"status": res["status"], "plan_id": res.get("plan_id"),
                     "approval_id": res.get("approval_id"),
                     "reason": res.get("reason") or res.get("error") or ""}
    out["tokens"] = budget.used - used_before
    out["stopped"] = budget.stopped
    saved = None
    if res.get("plan_id"):
        saved = reviews / f"{res['plan_id']}.json"
    else:
        new = sorted(p for p in reviews.glob("unsubmitted-*.json") if p.name not in before) if reviews.exists() else []
        saved = new[-1] if new else None
    if saved is not None and saved.exists():
        out["record_path"] = saved.relative_to(project_dir).as_posix()
        try:
            rec = json.loads(saved.read_text(encoding="utf-8"))
        except ValueError:
            rec = {}
        for kind, agent in (("drafter_runs", PLAN_AGENT), ("reviewer_runs", REVIEW_AGENT)):
            roles = [r for r, a in dispatch.roles if a == agent]
            for role, item in zip(roles, rec.get(kind) or []):
                out["roles"][role] = item.get("run_id", "")
                _add_row_for_run(budget, project_dir, role, item.get("run_id"))
    return out


# --------------------------------------------------------------------------- cost

def build_cost(budget, config, mode, wall_seconds, project_dir):
    rows = []
    for r in budget.rows:
        s = _summary(project_dir, r["run_id"]) if r.get("run_id") else None
        rows.append(dict(r, model=(s or {}).get("model", "")))
    tin, tout = sum(r["tokens_in"] for r in rows), sum(r["tokens_out"] for r in rows)
    limit = budget.tokens_per_pack
    cost = {"mode": mode, "rows": rows,
            "totals": {"tokens_in": tin, "tokens_out": tout, "tokens": tin + tout,
                       "run_seconds": round(sum(r["seconds"] for r in rows), 3),
                       "wall_seconds": round(wall_seconds, 3), "tokens_per_pack": limit,
                       "share_used_percent": round(100.0 * (tin + tout) / limit, 1),
                       "runs_launched": len(rows),
                       "retries": sum(1 for r in rows if "_retry" in r["role"]),
                       "max_at_once_observed": budget.max_at_once_observed},
            "agent_session": mode == "agent-session" or any(str(r["model"]).startswith("agent-session") for r in rows)}
    price = config.get("price_per_million_tokens") or {}
    if all(price.get(k) not in (None, "") for k in ("currency", "input", "output", "confirmed_by")):
        cost["money"] = {"currency": price["currency"],
                         "amount": round(tin / 1e6 * float(price["input"]) + tout / 1e6 * float(price["output"]), 4),
                         "confirmed_by": price["confirmed_by"]}
    return cost


def format_cost(cost):
    head = ("Estimated tokens (characters / 4) and sub-agent answer times - an agent-session check, "
            "not API usage or model latency" if cost.get("agent_session") else "Tokens and seconds")
    lines = [head, f"{'role':<34} {'run':<16} {'status':<14} {'steps':>5} {'in':>9} {'out':>8} "
                   f"{'secs':>8} {'max s':>7}"]
    for r in cost["rows"]:
        lines.append(f"{r['role']:<34} {r['run_id']:<16} {r['status']:<14} {r['steps']:>5} "
                     f"{r['tokens_in']:>9,} {r['tokens_out']:>8,} {r['seconds']:>8} "
                     f"{'' if r.get('max_seconds') is None else r['max_seconds']:>7}")
    t = cost["totals"]
    lines += [f"Total tokens {t['tokens']:,} (in {t['tokens_in']:,}, out {t['tokens_out']:,}); limit per pack "
              f"{t['tokens_per_pack']:,}, {t['share_used_percent']}% used",
              f"Run seconds {t['run_seconds']}; wall clock {t['wall_seconds']}; runs launched "
              f"{t['runs_launched']}; retries {t['retries']}; most at once {t['max_at_once_observed']}"]
    lines.append("Money: " + (f"{cost['money']['currency']} {cost['money']['amount']} (price confirmed by "
                              f"{cost['money']['confirmed_by']})" if cost.get("money")
                              else "not shown: no confirmed price in data/config_v2.json"))
    return lines


def cost_summary(pack_run_id, *, project_dir=PROJECT_DIR):
    path = Path(project_dir) / "runs" / pack_run_id / "cost.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise PackError(f"{pack_run_id} has no pack cost record (runs/{pack_run_id}/cost.json).")


# --------------------------------------------------------------------------- the run

def _record_path(pack_run_id, project_dir):
    return Path(project_dir) / "runs" / pack_run_id / RECORD


def load_record(pack_run_id, project_dir=PROJECT_DIR):
    if not re.fullmatch(r"RUN-[0-9a-f]{12}", pack_run_id or ""):
        raise PackError("Name the pack run as RUN- followed by 12 characters.")
    try:
        return json.loads(_record_path(pack_run_id, project_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise PackError(f"{pack_run_id} is not a pack run (no runs/{pack_run_id}/{RECORD}).")


def is_pack_run(pack_run_id, project_dir=PROJECT_DIR):
    return bool(re.fullmatch(r"RUN-[0-9a-f]{12}", pack_run_id or "")) and \
        _record_path(pack_run_id, project_dir).exists()


def run_pack(week, *, clients, project_dir=PROJECT_DIR, mode="live", run_options=None, write=True,
             investigate_fn=None):
    """The whole run. Returns the pack record (a dict); status "refused" if a gate failed before any
    model call. With write=False no Decision Log row, approval, pack record or frozen file is written
    and the plan stage is not run. (The unchanged v1 base still saves its Change and Enablement
    evidence pack, outputs/packs/PACK-<hash>.json, and each model run keeps its own trace folder.)"""
    project_dir = Path(project_dir)
    data_root = project_dir
    started = time.monotonic()
    opts = _opts(run_options)

    def refuse(reason):
        return {"status": "refused", "reason": reason, "pack_run_id": "", "mode": mode, "week": week}

    # 1. Gates, before any model call.
    try:
        latest = Data(data_root).latest_week
    except Exception as e:
        return refuse(f"the usage data cannot be read: {e}")
    if week != latest:
        return refuse(f"--week {week} is not this project's snapshot week ({latest}). A run is only built "
                      "for the snapshot the project holds; another week needs a project copy with that "
                      "snapshot.")
    as_of_wk = (Data(data_root).as_of - Data(data_root).usage[1][1]).days // 7 + 1
    if week != as_of_wk:                                   # T41 F2: page, cards and tools share one week
        return refuse(f"--week {week} does not match the week of config.json as_of_date "
                      f"({Data(data_root).as_of}, week {as_of_wk}). Set as_of_date to the last day of "
                      f"week {week}, or use the snapshot for that week.")
    log_path = _paths(project_dir)["log"]
    ok, message = decision_log.verify_chain(log_path)
    if not ok:
        return refuse("The Decision Log fails verification, so nothing was run. " + message)
    import load_data                                       # T41 F8: no model step on data that fails the check
    lines = []
    if not load_data.run(project_dir, out=lines.append):
        failed = [l.split()[1] for l in lines if l.strip().startswith("FAIL ")]
        return refuse("data check failed: " + ", ".join(failed) + " (python tower.py check shows why)")
    try:
        routed = router_v2.route(REQUEST, project_dir)
        config = runtime.load_config_v2(project_dir)
        budget = plan_mod.Budget(config)
        for agent in ("chief_of_staff", STEER_AGENT, "investigator", PLAN_AGENT):
            runtime.load_agent(agent, config, project_dir)
    except (router_v2.RoutingError, runtime.RuntimeConfigError, KeyError) as e:
        return refuse(str(e))
    if routed["status"] != "route" or routed["intent_id"] != "R1":
        return refuse("the request did not route to R1: " + routed["message"])
    if write:
        router_v2.log_route(routed, project_dir)

    # 2. The deterministic base run.
    base_run = pack.start(project_dir, REQUEST) if write else _base_run_nolog(project_dir)
    for a in read_rows(_paths(project_dir)["approvals"]):
        if a["approval_type"] == "A5" and a["status"] == "Pending" and pack._run_of(a, project_dir) == base_run["run_id"]:
            return refuse(f"{a['item_ref']} from the same base run ({base_run['run_id']}) is already waiting "
                          f"for A5 ({a['approval_id']}). No model was called.")

    # 3. Flags, eligible items, budget, ids.
    flags = flags_mod.build_flags(project_dir, data_root)
    eligible = flags_mod.eligible_items(flags, project_dir=project_dir, data_root=data_root)
    pack_run_id = runtime.new_run_id()
    versions = versions_v2(project_dir)
    names = runtime.blocked_names(project_dir)
    folder = project_dir / "runs" / pack_run_id
    role_runs = {}

    # 4. The one planning call.
    plan_res = plan_mod.choose(flags, eligible, client=_LazyClient(clients, "planning"),
                               project_dir=project_dir, budget=budget, parent_run_id=pack_run_id,
                               run_options=opts("planning"))
    if plan_res.get("run_id"):
        role_runs["planning"] = plan_res["run_id"]

    # 5. The wave, the join and the log rows.
    outcomes = wave.run_wave(plan_res["runs"], clients=clients, project_dir=project_dir,
                             data_root=data_root, parent_run_id=pack_run_id, budget=budget,
                             investigate_fn=investigate_fn, run_options=run_options)
    joined = wave.join(outcomes)
    for o in outcomes:
        for a in o["attempts"]:
            if a["run_id"]:
                role_runs[a["role"]] = a["run_id"]
    if write:
        wave.log_rows(plan_res, outcomes, project_dir=project_dir, request=REQUEST, versions=versions,
                      pack_run_id=pack_run_id)
        if joined["hold"]:
            decision_log.append_entry(
                request=REQUEST, agent=wave.AGENT, entry_type="Recommendation", human_decision="Pending",
                item_ref=pack_run_id,
                recommendation=f"{incident.HOLD_PREFIX}: {len(joined['figure_conflicts'])} figure(s) have "
                               "two values across Investigator runs. A5 is not raised until the system "
                               "owner records the cause (python tower.py incident record).",
                evidence=f"pack-v2 run: {pack_run_id}; runs: "
                         + ", ".join(o["run_id"] for o in outcomes if o["usable"] and o["run_id"]),
                path=log_path, project_dir=project_dir)

    # 6. Follow-up checks that are due.
    follow_ups = follow_ups_due(project_dir, data_root, config.get("follow_up") or {}) \
        if config.get("follow_up") else []
    if write:
        for f in follow_ups:
            decision_log.append_entry(
                request=REQUEST, agent=wave.AGENT, entry_type="Recommendation", human_decision="Pending",
                item_ref=pack_run_id,
                recommendation=f"Follow-up check for {f['function']} (plan approved in week "
                               f"{f['approval_week']}): " + (f["result"] if f["status"] == "complete"
                                                              else "insufficient data") + ". A comparison, not proof of cause.",
                evidence=f"pack-v2 run: {pack_run_id}; {versions}", path=log_path, project_dir=project_dir)

    # 7. Change and Enablement for the top issue.
    issue = base_run["sections"].get("top_issue")
    plan_stage = {"result": {"status": "no_plan", "plan_id": None, "approval_id": None,
                             "reason": "no function is Stalling or on Watch"},
                  "record_path": "", "tokens": 0, "stopped": False, "roles": {}}
    if issue and write:
        plan_stage = _plan_stage(issue["function"], clients=clients, budget=budget, config=config,
                                 project_dir=project_dir, names=names)
    elif issue:
        plan_stage["result"] = {"status": "not_run", "plan_id": None, "approval_id": None,
                                "reason": "the plan stage is not run when nothing may be written"}
    plan_result = plan_stage["result"]
    role_runs.update(plan_stage["roles"])

    # 8. The pack draft and its review.
    decisions = pack_v2.decisions_v2(base_run, project_dir)
    as_of = ((base_run["sections"].get("adoption") or {}).get("data") or
             (base_run["sections"].get("value_risk") or {}).get("data") or {}).get("as_of_date") \
        or flags.get("as_of")
    licence = pack_v2.licence_lines(data_root, as_of)
    labels = labels_origin(data_root, week)
    verdicts = project_dir / review_submit.VERDICT_LOG if write else \
        Path(tempfile.mkdtemp(prefix="ct_verdicts_")) / "verdicts.csv"       # nothing is written to the project
    stage = _draft_and_review(
        pack_run_id=pack_run_id, week=week, base_run=base_run, config=config, project_dir=project_dir,
        names=names, budget=budget, clients=clients, opts=opts, decisions=decisions, outcomes=outcomes,
        joined=joined, follow_ups=follow_ups, plan_result=plan_result, licence=licence, labels=labels,
        log_path=verdicts, versions=versions)
    role_runs.update(stage["role_runs"])
    result, text = stage["result"], stage["text"]

    if result["status"] == "check_failed":
        status = "blocked"
    elif joined["hold"]:
        status = "held_figures_disagree"
    else:
        status = "ready"
    problems = result["check_problems"] if status == "blocked" else []
    words = pack._words(text)
    cost = build_cost(budget, config, mode, time.monotonic() - started, project_dir)
    record = {
        "pack_run_id": pack_run_id, "status": status, "week": week, "mode": mode, "write": write,
        "base_run_id": base_run["run_id"], "flags": flags, "eligible": eligible,
        "plan": {k: plan_res.get(k) for k in ("runs", "dropped", "model_status", "run_id", "problem")},
        "outcomes": outcomes, "join": joined, "follow_ups": follow_ups,
        "plan_result": plan_result,
        "plan_stage": {"record_path": plan_stage["record_path"], "tokens": plan_stage["tokens"],
                       "stopped": plan_stage["stopped"], "roles": plan_stage["roles"]},
        "decisions": decisions, "licence": licence, "steer": stage["ctx"]["steer"],
        "steer_history": stage["steer_history"], "review": stage["review"],
        "pack_text": text, "pack_sha256": _sha(text), "words": words, "figures_checked": stage["figures"],
        "problems": problems, "evidence_estimate_tokens": stage["evidence_estimate"],
        "evidence_trimmed": stage["evidence_trimmed"], "evidence_too_large": stage["evidence_too_large"],
        "sp_id": None, "approval_id": None, "role_runs": role_runs, "labels_origin": labels,
        "versions": versions, "routing_v2_fingerprint": routed.get("routing_v2_fingerprint", ""),
        "limits": {"agents": {k: {kk: v.get(kk) for kk in ("max_steps", "max_seconds", "max_tokens",
                                                               "max_output_tokens")}
                              for k, v in (config.get("agents") or {}).items()},
                   "budget": config.get("budget"), "parallel": config.get("parallel")},
        "cost": cost}
    if write:
        _dump(folder / RECORD, record)
        (folder / "draft.md").write_text(text, encoding="utf-8")
        _dump(folder / "cost.json", cost)
        if status == "ready":
            try:
                submit(pack_run_id, project_dir=project_dir)
            except PackError as e:
                record = load_record(pack_run_id, project_dir)
                record.update(status="blocked", problems=[str(e)])
                _dump(folder / RECORD, record)
            record = load_record(pack_run_id, project_dir)
    return record


# --------------------------------------------------------------------------- submit and card

def _ctx_from_record(record, base_run):
    return {"pack_run_id": record["pack_run_id"], "week": record["week"], "base_run": base_run,
            "decisions": record["decisions"], "outcomes": record["outcomes"], "join": record["join"],
            "follow_ups": record["follow_ups"], "plan_result": record["plan_result"],
            "licence": record["licence"], "steer": record["steer"],
            "labels_origin": record["labels_origin"], "hold": bool(record["join"]["hold"]),
            "versions_v2": record.get("versions", "")}


def submit(pack_run_id, *, project_dir=PROJECT_DIR):
    """Raise A5 for a finished pack. No model call. Refuses (PackError, nothing written) if the pack is
    blocked, held with the cause not yet recorded, edited, out of date or already submitted."""
    project_dir = Path(project_dir)
    record = load_record(pack_run_id, project_dir)
    if record["status"] == "blocked":
        raise PackError(f"{pack_run_id} is blocked (a code check failed), so it cannot be submitted: "
                        + "; ".join(record.get("problems") or []))
    if record.get("approval_id"):
        raise PackError(f"{pack_run_id} was already submitted as {record['sp_id']} ({record['approval_id']}).")
    if record["status"] not in SUBMITTABLE:
        raise PackError(f"{pack_run_id} has status {record['status']} and cannot be submitted.")
    if record["join"]["hold"] and not incident.hold_released(pack_run_id, project_dir):
        raise PackError(f"A5 is held for {pack_run_id}: the Investigators' figures disagree. The system owner "
                        f"records the cause with 'python tower.py incident record {pack_run_id} --cause "
                        "\"...\"', then runs 'python tower.py pack-v2 submit " + pack_run_id + "'. Nothing was written.")
    text = record["pack_text"]
    if _sha(text) != record["pack_sha256"]:
        raise PackError(f"The saved pack text of {pack_run_id} has been edited since it was built. Nothing was written.")
    base_run = pack.load_run(record["base_run_id"], project_dir)
    problems, figures = pack_v2.check_pack(text, _ctx_from_record(record, base_run))
    if problems:
        raise PackError("The pack no longer passes its checks, so nothing was submitted:\n  - "
                        + "\n  - ".join(problems))
    if not pack._still_current(base_run, project_dir):
        raise PackError("The data, settings, routing or instructions have changed since this run. "
                        "Run 'pack-v2' again. Nothing was written.")
    built_with = record.get("versions") or ""
    if versions_v2(project_dir) != built_with:      # a held pack can be submitted days after it was built
        raise PackError(f"The v2 settings, routing or instructions have changed since this run (built with "
                        f"{built_with}; now {versions_v2(project_dir)}). Run 'pack-v2' again. Nothing was "
                        "written.")
    paths = _paths(project_dir)
    ok, message = decision_log.verify_chain(decision_log.ensure_log(paths["log"]))
    if not ok:
        raise PackError("The Decision Log fails verification, so nothing was written. " + message)
    check_writable([paths["approvals"], paths["log"]])
    rows = read_rows(paths["approvals"])
    for a in rows:
        if a["approval_type"] == "A5" and a["status"] == "Pending" and pack._run_of(a, project_dir) == base_run["run_id"]:
            raise PackError(f"{a['item_ref']} from this base run is already waiting for A5 "
                            f"({a['approval_id']}). Nothing was written.")
    sp_id = next_id([{"r": a["item_ref"]} for a in rows if a["item_ref"].startswith("SP-")], "r", "SP-", 4)
    frozen = project_dir / pack.FROZEN_DIR / f"{sp_id}.md"
    if frozen.exists():
        raise PackError(f"{frozen.name} already exists; nothing was written.")
    role = "Programme lead"
    approvers = pack._config(project_dir).get("approvers", {})
    now = decision_log.utc_now()
    frozen.parent.mkdir(parents=True, exist_ok=True)
    frozen.write_text(text.replace("# Steering pack (DRAFT)", f"# Steering pack {sp_id} (DRAFT)", 1),
                      encoding="utf-8")
    fp = pack.file_fingerprint(frozen)
    row = {"approval_id": next_id(rows, "approval_id", "APR-", 4), "created": now, "approval_type": "A5",
           "item_ref": sp_id, "item_file": (pack.FROZEN_DIR / frozen.name).as_posix(), "requested_by": pack.AGENT,
           "approver_role": role, "approver_name": approvers.get(role, ""), "status": "Pending",
           "item_status": "Draft", "decided_at": "", "reason": ""}
    write_rows(paths["approvals"], rows + [row])
    review = record["review"]
    decisions = record["decisions"]
    also = sum(len(v) for v in (decisions.get("also_pending_by_tier") or {}).values())
    decision_log.append_entry(
        request=REQUEST, agent=pack.AGENT, entry_type="Recommendation", human_decision="Pending",
        item_ref=sp_id,
        recommendation=(f"Steering pack {sp_id} drafted from {base_run['run_id']} (pack-v2 run "
                        f"{pack_run_id}): {len(decisions['needed'])} decisions needed, {also} also pending. "
                        f"Approval {row['approval_id']} (A5) to {row['approver_name']}, {role}."),
        evidence=(f"pack fingerprint: {fp}; run: {base_run['run_id']}; pack-v2 run: {pack_run_id}; "
                  f"review: {review['status']}; provenance check: {figures} figures, 0 unmatched; "
                  f"{built_with}"),
        path=paths["log"], timestamp=now, project_dir=project_dir)
    _dump(project_dir / review_submit.REVIEW_DIR / f"{sp_id}.json",
          dict(review, pack_run_id=pack_run_id, base_run_id=base_run["run_id"]))
    record.update(status="submitted" if review["status"] == "passed" else "submitted_review_failed",
                  sp_id=sp_id, approval_id=row["approval_id"], approver=row["approver_name"],
                  frozen_fingerprint=fp, frozen_file=row["item_file"], figures_checked=figures)
    _dump(_record_path(pack_run_id, project_dir), record)
    return {"sp_id": sp_id, "file": frozen, "fingerprint": fp, "approval_id": row["approval_id"],
            "approver": row["approver_name"], "status": record["status"]}


def review_block(result):
    lines = ["REVIEW FAILED", ""]
    if not result.get("findings"):
        lines.append("The Reviewer's answer could not be used, so the draft is not cleared.")
    for f in result.get("findings") or []:
        lines.append(f"- [{f.get('severity', '')}] {f.get('type', '')}: "
                     f"{f.get('sentence') or '(no single sentence)'}")
        lines.append(f"  Evidence: {f.get('evidence', '')}")
    lines += ["", "The programme lead decides at A5. Nothing has been approved or sent."]
    return "\n".join(lines)


def stored_review(approval_id, project_dir=PROJECT_DIR):
    """The saved review result of a v2 pack's A5, or None (a v1 pack, or not an A5)."""
    project_dir = Path(project_dir)
    try:
        apr = next((r for r in read_rows(_paths(project_dir)["approvals"])
                    if r["approval_id"] == approval_id), None)
    except Exception:
        return None
    if not apr or apr["approval_type"] != "A5":
        return None
    path = project_dir / review_submit.REVIEW_DIR / f"{apr['item_ref']}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def card(approval_id, project_dir=PROJECT_DIR):
    """The unchanged A5 card, with the Reviewer's findings above it when review failed. A pass adds nothing."""
    text = approvals.card(approval_id, project_dir)
    stored = stored_review(approval_id, project_dir)
    if stored and stored.get("status") == "review_failed":
        return review_block(stored) + "\n\n" + text
    return text


# --------------------------------------------------------------------------- replay

def _outcome_view(o):
    return {"slot": o["slot"], "status": o["status"], "usable": o["usable"],
            "hypotheses": (o.get("report") or {}).get("hypotheses"), "facts": o.get("facts"),
            "problems": o.get("problems")}


def replay_pack(pack_run_id, *, project_dir=PROJECT_DIR):
    """Re-run every model stage from the saved responses. Returns (equal, differences, info).
    The plan stage is taken from the saved record (limit L4). Nothing is written to the Decision Log,
    approvals or any frozen file; traces go to runs/<pack run>/replays/<stamp>/."""
    project_dir = Path(project_dir)
    data_root = project_dir
    record = load_record(pack_run_id, project_dir)
    stamp = _utc_stamp()
    rdir = project_dir / "runs" / pack_run_id / "replays" / stamp
    rdir.mkdir(parents=True, exist_ok=True)
    config = runtime.load_config_v2(project_dir)
    names = runtime.blocked_names(project_dir)
    saved_roles = record.get("role_runs") or {}
    diffs = []

    def factory(role):
        rid = saved_roles.get(role)
        return ReplayClient(project_dir / "runs" / rid / "responses") if rid else _MissingClient(role)

    def opts(role):
        return {"replay": True, "run_id": f"{saved_roles.get(role) or role}-REPLAY-{stamp}",
                "run_dir": rdir / role}

    clients = RoleClients(factory)
    flags = flags_mod.build_flags(project_dir, data_root)
    if _canon(flags) != _canon(record["flags"]):
        diffs.append("flags")
    eligible = flags_mod.eligible_items(flags, project_dir=project_dir, data_root=data_root)
    budget = plan_mod.Budget(config)
    plan_res = plan_mod.choose(flags, eligible, client=_LazyClient(clients, "planning"),
                               project_dir=project_dir, budget=budget, parent_run_id=pack_run_id,
                               run_options=opts("planning"))
    view = lambda p: {"runs": p["runs"], "dropped": p["dropped"], "model_status": p["model_status"]}
    if _canon(view(plan_res)) != _canon(view(record["plan"])):
        diffs.append("plan")
    outcomes = wave.run_wave(plan_res["runs"], clients=clients, project_dir=project_dir, data_root=data_root,
                             parent_run_id=pack_run_id, budget=budget, run_options=opts)
    saved = {o["slot"]: o for o in record["outcomes"]}
    for o in outcomes:                       # original run ids, so the text and the join can match
        s = saved.get(o["slot"])
        if s:
            o["run_id"] = s["run_id"]
            for a, sa in zip(o["attempts"], s["attempts"]):
                a["run_id"] = sa["run_id"]
    if _canon([_outcome_view(o) for o in outcomes]) != _canon([_outcome_view(o) for o in record["outcomes"]]):
        diffs.append("outcomes")
    joined = wave.join(outcomes)
    if _canon(joined) != _canon(record["join"]):
        diffs.append("join")

    base_run = pack.load_run(record["base_run_id"], project_dir)
    plan_stage = record.get("plan_stage") or {}
    budget.settle(0, int(plan_stage.get("tokens") or 0))
    if plan_stage.get("stopped"):
        budget.stop()
    licence = pack_v2.licence_lines(data_root, ((base_run["sections"].get("adoption") or {}).get("data") or
                                                (base_run["sections"].get("value_risk") or {}).get("data") or {}
                                                ).get("as_of_date") or flags.get("as_of"))
    if _canon(licence) != _canon(record["licence"]):
        diffs.append("licence")
    versions = versions_v2(project_dir)          # shown in the page header, so a change is a difference
    if versions != record.get("versions"):
        diffs.append("versions")
    stage = _draft_and_review(
        pack_run_id=pack_run_id, week=record["week"], base_run=base_run, config=config,
        project_dir=project_dir, names=names, budget=budget, clients=clients, opts=opts,
        decisions=record["decisions"], outcomes=outcomes, joined=joined, follow_ups=record["follow_ups"],
        plan_result=record["plan_result"], licence=licence, labels=record["labels_origin"],
        log_path=rdir / "verdicts.csv", replay=True, versions=versions)
    if [h["steer"] for h in stage["steer_history"]] != [h["steer"] for h in record["steer_history"]]:
        diffs.append("steer")
    mine, theirs = stage["review"], record["review"]
    if _canon([mine["status"], mine["verdicts"], mine["findings"]]) != \
            _canon([theirs["status"], theirs["verdicts"], theirs["findings"]]):
        diffs.append("review")
    sha = _sha(stage["text"])
    if sha != record["pack_sha256"]:
        diffs.append("pack_text_sha256")
    info = {"stamp": stamp, "replay_dir": rdir.relative_to(project_dir).as_posix(), "text_sha256": sha,
            "notes": [PLAN_STAGE_NOTE,
                      "Also taken from the saved record: the base run, the decisions list, the follow-up "
                      "results, and the SP, PLAN and APR ids."]}
    return not diffs, diffs, info


# --------------------------------------------------------------------------- command line

def _opt(args, name):
    if name in args:
        i = args.index(name)
        if i + 1 < len(args) and not args[i + 1].startswith("--"):
            return args[i + 1]
    return None


def summary_lines(record):
    out = [f"PACK-V2 RUN {record['pack_run_id']} - {record['mode']} - synthetic data",
           f"Status: {record['status']}"]
    p = record["plan"]
    out.append(f"Planning call: {p['model_status']}" + (f" ({p['problem']})" if p.get("problem") else "")
               + f"; runs planned {len(p['runs'])}, choices dropped {len(p['dropped'])}")
    for o in record["outcomes"]:
        extra = f" after {len(o['attempts'])} attempts" if len(o["attempts"]) > 1 else ""
        out.append(f"  Investigator slot {o['slot']} {o['menu_id']} {' '.join(map(str, o['slots'].values()))}: "
                   f"{o['status']}{extra}")
    pr = record["plan_result"]
    out.append(f"Plan stage (Change and Enablement): {pr['status']}" + (f" ({pr['reason']})" if pr.get("reason") else ""))
    for h in record["steer_history"]:
        out.append(f"Steer call {h['role']}: {h['status']}; " + ("kept" if h["steer"] else
                   "dropped - " + (h["dropped_because"] or "empty")))
    rv = record["review"]
    out.append(f"Pack review: {', '.join(rv['verdicts']) or 'not called'} ({rv['status']})"
               + (f"; {rv['error']}" if rv.get("error") else ""))
    unmatched = sum(len(x.split(": ", 1)[1].split(", ")) for x in record["problems"]
                    if x.startswith("figures not found"))
    out.append(f"Pack built: {'yes' if record['pack_text'] else 'no'}; {record['words']} words; provenance "
               f"{record['figures_checked']} figures checked, {unmatched} unmatched")
    if record["problems"]:
        out += ["  - " + x for x in record["problems"]]
    if record.get("sp_id"):
        out.append(f"Submitted {record['sp_id']} as A5 {record['approval_id']} to {record.get('approver', '')} "
                   "(Programme lead). Nothing has been shared or approved.")
        out.append(f"See it: python tower.py show {record['approval_id']}")
    elif record["status"] == "held_figures_disagree":
        out.append("A5 is held: the Investigators' figures disagree. See incident record in the contract.")
    return out + [""] + format_cost(record["cost"])


def _factory_live(config, names):
    return lambda role: LiveClient(config["client"], blocked_names=names)


def _factory_session(config, names, session_dir, wait_seconds):
    from tools.session_client import FileClient
    return lambda role: FileClient(Path(session_dir) / role, wait_seconds=wait_seconds, blocked_names=names)


def main(args, out=print, project_dir=PROJECT_DIR):
    try:
        return _main(args, out, Path(project_dir))
    except (router_v2.RoutingError, PackError, runtime.RuntimeConfigError, decision_log.LogError,
            incident.IncidentError) as e:
        out("STOPPED: " + str(e))
        return 1


def _main(args, out, project_dir):
    cmd = args[:1]
    if cmd == ["route-v2"] and len(args) >= 2:
        result = router_v2.route(" ".join(args[1:]), project_dir)
        row = router_v2.log_route(result, project_dir)
        out(f"{result['status'].upper()}: {result['message']}")
        if result["status"] == "route":
            out("Run one command; it calls the handlers in this fixed order itself:")
            out("  python tower.py pack-v2 --week N")
        out(f"Logged {row['log_id']} (Routing). Matched: {', '.join(result['matched']) or 'nothing'}. "
            f"routing_v2.csv {result['routing_v2_fingerprint']}.")
        return 0
    if cmd == ["pack-v2"]:
        if args[1:2] == ["submit"] and len(args) >= 3:
            sub = submit(args[2], project_dir=project_dir)
            out(f"Submitted {sub['sp_id']} ({sub['file'].relative_to(project_dir).as_posix()}), fingerprint "
                f"{sub['fingerprint'][:12]}.")
            out(f"Approval {sub['approval_id']} (A5) sent to {sub['approver']}, Programme lead. Nothing has been shared.")
            return 0
        try:
            week = int(_opt(args, "--week"))
        except (TypeError, ValueError):
            out("Give the week: python tower.py pack-v2 --week 26 [--session DIR] [--wait-seconds N]")
            return 2
        config = runtime.load_config_v2(project_dir)
        names = runtime.blocked_names(project_dir)
        session = _opt(args, "--session")
        if session:
            try:
                wait = float(_opt(args, "--wait-seconds") or 3600)
            except ValueError:
                out("--wait-seconds must be a number.")
                return 2
            out(AGENT_SESSION_NOTE)
            clients, mode = RoleClients(_factory_session(config, names, session, wait)), "agent-session"
        else:
            clients, mode = RoleClients(_factory_live(config, names)), "live"
        record = run_pack(week, clients=clients, project_dir=project_dir, mode=mode)
        if record["status"] == "refused":
            out("STOPPED: " + record["reason"])
            return 1
        for line in summary_lines(record):
            out(line)
        return 0 if record["status"] in ("submitted", "submitted_review_failed") else 1
    if cmd == ["replay"] and len(args) == 2:
        equal, diffs, info = replay_pack(args[1], project_dir=project_dir)
        out(f"REPLAY of {args[1]} (pack run) - re-run from saved model responses, not a live run; "
            f"traces in {info['replay_dir']}")
        for n in info["notes"]:
            out(n)
        if equal:
            out(f"REPLAY {args[1]}: EQUAL - plan runs and drops, every Investigator outcome, the join, the "
                f"steer text, the pack review verdicts and the SHA-256 of the pack text ({info['text_sha256'][:12]}) "
                "all match the original run.")
            return 0
        out(f"REPLAY {args[1]}: DIFFERENT: " + ", ".join(diffs))
        return 1
    if cmd == ["cost"] and len(args) == 2:
        for line in format_cost(cost_summary(args[1], project_dir=project_dir)):
            out(line)
        return 0
    if cmd == ["show"] and len(args) == 2:
        out(card(args[1], project_dir))
        return 0
    if cmd == ["incident"] and args[1:2] == ["record"] and len(args) >= 3:
        row = incident.record(args[2], _opt(args, "--cause"), project_dir=project_dir)
        out(f"Recorded {row['log_id']} (Correction). The hold on {args[2]} is released. Now run: "
            f"python tower.py pack-v2 submit {args[2]}")
        return 0
    out("Usage: python tower.py route-v2 \"REQUEST\" | pack-v2 --week N [--session DIR] [--wait-seconds N] | "
        "pack-v2 submit RUN-... | incident record RUN-... --cause \"...\"")
    return 2
