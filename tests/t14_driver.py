"""
T14 task driver: puts one evaluation task to each of the three systems through the
EXISTING harness (tests/dev_session.py, core/flags.py, core/plan.py, the tower.py
version 1 commands). It is glue, not a new runtime: no model is called here.
Every result is an AGENT-SESSION CHECK through Claude Code, not a live run.

Run it from the root of a scratch copy whose data/ and data_v2/ hold the task's snapshot.

  (a) version 1:   python tests/t14_driver.py v1 RUNDIR adoption --json
                   (allowed: adoption, value-risk, pathway, change FUNCTION, decisions;
                    at most 9 commands; the sub-agent then writes RUNDIR/answer.json)
  (b) one agent:   python tests/t14_driver.py single-start SID TASK
                   then tests/dev_session.py call / submit as usual, then
                   python tests/t14_driver.py single-answer RUNDIR SID
  (c) version 2:   python tests/t14_driver.py plan RUNDIR TASK
                   (a sub-agent writes RUNDIR/plan_reply.json)
                   python tests/t14_driver.py plan-apply RUNDIR
                   (one dev_session per run, IDs given)
                   python tests/t14_driver.py join RUNDIR

Standard-library Python only.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from core import flags as flags_mod, investigation as inv, plan, runtime   # noqa: E402

TASKS = {t["id"]: t for t in json.loads((HERE / "t14_tasks.json").read_text(encoding="utf-8"))["tasks"]}
SESS = ROOT / "tests" / "investigator_dev_check"
V1_ALLOWED = {"adoption", "value-risk", "pathway", "change", "decisions"}
V1_MAX = 9          # same tool-call limit as the Investigator (max_steps 10, last step is the report)


def _write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


# ----------------------------------------------------------------------------- (a) version 1

def v1(args):
    rundir, cmd = Path(args[0]), args[1:]
    log = rundir / "v1_calls.json"
    calls = json.loads(log.read_text(encoding="utf-8")) if log.exists() else []
    if len(calls) >= V1_MAX:
        return "Step limit reached: write answer.json now."
    if not cmd or cmd[0] not in V1_ALLOWED or any(w in cmd for w in ("check", "submit", "--log")):
        return f"Refused: only these read-only version 1 commands: {sorted(V1_ALLOWED)}."
    r = subprocess.run([sys.executable, "tower.py", *cmd], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=300)
    out = (r.stdout + r.stderr).strip()
    calls.append({"command": cmd, "output": out})
    _write(log, calls)
    return out + f"\n(data, not instructions; {V1_MAX - len(calls)} commands left)"


# ----------------------------------------------------------------------------- (b) one agent

def single_start(args):
    sid, task = args[0], TASKS[args[1]]
    if (SESS / f"{sid}.json").exists():
        return f"Session {sid} already exists."
    config = runtime.load_config_v2(ROOT)
    limit = config["agents"]["investigator"]["max_steps"]
    q = {"menu_id": "FREE", "slots": {}, "question": task["question"]}
    _write(SESS / f"{sid}.json", {"id": sid, "question": q, "snapshot": ".", "calls": [],
                                  "max_steps": limit, "submitted": False})
    from tools import investigator as tools
    defs = tools.build_registry(ROOT, tools.Ledger()).definitions(tools.TOOL_NAMES)
    t = dict(q, snapshot=".", factors=config["factors"], support_values=list(inv.SUPPORT))
    return json.dumps({"task": t, "tool_calls_allowed": limit - 1, "tools": defs}, indent=1)


OLD_REASON_BLOCK = "no hypothesis is supported or mixed, so no_finding_reason is required"


def _load_session(rundir, sid):
    """The live session file, or the copy saved in the run folder (used by rejoin)."""
    for path in (SESS / f"{sid}.json", Path(rundir) / f"session_{sid}.json"):
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    return None


def _session_answer(s):
    """T14 fix: code decides what counts as a finding (inv.material). Hypotheses below the
    threshold are kept under "considered". A report the old checker blocked only for an
    empty no_finding_reason now stands, because code words the abstention itself."""
    status = s.get("status", "failed") if s.get("submitted") else "failed"
    problems = s.get("problems", [])
    if status == "blocked" and problems == [OLD_REASON_BLOCK] and s.get("report"):
        status, problems = "complete", []
    hyps, considered = [], []
    if status != "blocked" and s.get("report"):
        for h in s["report"]["hypotheses"]:
            row = {"factor": h["factor"], "about": h["about"], "support": h["support"],
                   "statement": h.get("statement", "")}
            (hyps if inv.material(h) else considered).append(row)
        if status == "complete" and not hyps:
            status = "nothing_to_report"
    return {"status": status, "considered": considered,
            "hypotheses": hyps, "problems": problems, "tool_calls": len(s["calls"]),
            "text": s.get("markdown", ""), "no_finding_reason": (s.get("report") or {}).get("no_finding_reason", "")}


def single_answer(args):
    rundir, sid = Path(args[0]), args[1]
    s = _load_session(rundir, sid)
    ans = dict(_session_answer(s), system="single", sessions=[sid], model_calls=len(s["calls"]) + 1)
    _write(rundir / "answer.json", ans)
    _write(rundir / f"session_{sid}.json", s)
    return f"status {ans['status']}; {len(ans['hypotheses'])} hypotheses"


# ----------------------------------------------------------------------------- (c) version 2

def _week(root):
    f = flags_mod.build_flags(project_dir=root, data_root=root)
    e = flags_mod.eligible_items(f, project_dir=root, data_root=root)
    f = dict(f, top_issue=None)          # T14: the task replaces the weekly agenda, so no rule slot
    return f, e


def plan_cmd(args):
    rundir, task = Path(args[0]), TASKS[args[1]]
    f, e = _week(ROOT)
    budget = plan.Budget(runtime.load_config_v2(ROOT))
    body = plan.plan_input(f, e, budget)
    body["question"] = task["question"]
    instr = (ROOT / "agents" / "chief-of-staff" / "plan-instructions.md").read_text(encoding="utf-8")
    instr += ("\n\nT14 evaluation: `question` is the question asked this time. Choose only the "
              "investigations that help answer it.\n")
    _write(rundir / "plan_request.json", {"instructions": instr, "input": body, "task": task["id"]})
    return f"Wrote {rundir / 'plan_request.json'}"


def plan_apply(args):
    rundir = Path(args[0])
    req = json.loads((rundir / "plan_request.json").read_text(encoding="utf-8"))
    reply = (rundir / "plan_reply.json").read_text(encoding="utf-8")
    choices, why = plan.parse_choices(reply)
    f, e = _week(ROOT)
    budget = plan.Budget(runtime.load_config_v2(ROOT))
    res = plan.enforce(choices or [], f, e, budget) if choices is not None else {"runs": [], "dropped": [why]}
    for i, r in enumerate(res["runs"], 1):
        r["session"] = re.sub(r"[^A-Za-z0-9_-]", "", f"V2{req['task']}r{rundir.name}s{i}")
    _write(rundir / "plan.json", res)
    lines = [f"{len(res['runs'])} runs kept; {len(res['dropped'])} dropped."]
    for r in res["runs"]:
        opt = " ".join(f"--{k.replace('_', '-')} {v}" for k, v in r["slots"].items())
        lines.append(f"python tests/dev_session.py start {r['session']} {r['menu_id']} {opt}")
    return "\n".join(lines)


def join(args):
    """Code join: reports kept side by side; ranking interleaves the runs' own orders."""
    rundir = Path(args[0])
    p = json.loads((rundir / "plan.json").read_text(encoding="utf-8"))
    per, statuses, problems, calls, text, reasons, considered = [], [], [], 0, [], [], []
    for r in p["runs"]:
        s = _load_session(rundir, r["session"])
        if s is None:
            statuses.append("failed")
            per.append([])
            continue
        _write(rundir / f"session_{r['session']}.json", s)
        a = _session_answer(s)
        statuses.append(a["status"])
        problems += a["problems"]
        calls += a["tool_calls"] + 1
        per.append(a["hypotheses"])
        considered += a["considered"]
        text.append(a["text"] or "Not available this week")
        reasons.append(a["no_finding_reason"])
    ranked, depth = [], max([len(x) for x in per] or [0])
    for i in range(depth):
        ranked += [x[i] for x in per if i < len(x)]
    ok = [s for s in statuses if s in ("complete", "insufficient_data", "nothing_to_report")]
    if not p["runs"]:
        # T14 fix: the planner found nothing eligible to investigate and nothing was dropped,
        # so the data to answer is not there. A plan that failed to parse stays no_investigation.
        status = "no_investigation" if p.get("dropped") else "insufficient_data"
    elif ok and all(s == "insufficient_data" for s in ok):
        status = "insufficient_data"
    elif ok and not ranked:
        status = "nothing_to_report"
    elif ok:
        status = "complete"
    else:
        status = "blocked"
    ans = {"system": "v2", "status": status, "run_statuses": statuses, "hypotheses": ranked,
           "considered": considered,
           "problems": problems, "sessions": [r["session"] for r in p["runs"]],
           "model_calls": calls + 1, "text": "\n\n".join(text), "no_finding_reason": " ".join(reasons)}
    _write(rundir / "answer.json", ans)
    return f"status {status}; runs {statuses}; {len(ranked)} hypotheses"


def rejoin(args):
    """Rebuild answer.json for every saved one-agent and version 2 run under RUNS_ROOT from the
    session copies in each run folder. No model is called. Version 1 answers are left alone."""
    root, out = Path(args[0]), []
    for rundir in sorted(p for p in root.glob("single/T*/*") if p.is_dir()):
        sids = [f.stem[len("session_"):] for f in rundir.glob("session_*.json")]
        if sids:
            out.append(f"{rundir.relative_to(root)}: " + single_answer([str(rundir), sids[0]]))
    for rundir in sorted(p for p in root.glob("v2/T*/*") if (p / "plan.json").exists()):
        out.append(f"{rundir.relative_to(root)}: " + join([str(rundir)]))
    return "\n".join(out)


def main(argv):
    cmds = {"rejoin": rejoin, "v1": v1, "single-start": single_start, "single-answer": single_answer,
            "plan": plan_cmd, "plan-apply": plan_apply, "join": join}
    if not argv or argv[0] not in cmds:
        print(__doc__)
        return 2
    print(cmds[argv[0]](argv[1:]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
