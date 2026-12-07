"""
T41 week driver (Part B). Agent-session checks only: every model answer is written by a Haiku
sub-agent through tests/t41_session.py; nothing here is a live model run.

  python tests/t41_weeks.py init --project P
      one continuous scratch project (tests/t37_helpers.make_project, the system check's config edit)
  python tests/t41_weeks.py week --project P --week N --session S --out DIR [--wait-seconds 3000]
      B1 one week: overlay snapshots/week_N (only files that differ from week_26, so approvals,
      the Decision Log and the register carry forward), planted labels, route, pack-v2 --week N,
      run checker, cost, A5, triage of the week's new ideas, A3/A4, follow-up check if due,
      Decision Log chain. Writes DIR/week_N.json and DIR/week_N_console.txt.
  python tests/t41_weeks.py pack --org ORG --session S --out DIR      B3: week 26 pack on an extra org
  python tests/t41_weeks.py investigate --org ORG --session S --out DIR
      B4: one Investigator run on the top-issue question (M1, the function flags.top_issue names)

Approvals are made by the fictional approvers in data/config.json: test stand-ins, not anyone's
decision. Synthetic data only. Standard-library Python only.
"""
import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
from tests.system_check import REQUEST, config_edit          # noqa: E402  (same settings as T38)
from tests.t37_helpers import make_project                    # noqa: E402

SNAP = PROJECT / "snapshots"
PROPOSER = "Test Proposer (fictional)"
FOLLOW_UP_WEEKS = 4                                           # core/follow_up.py: four weeks after approval


def tower(root, *args, script="tower.py", cwd=None):
    p = subprocess.run([sys.executable, script, *map(str, args)], cwd=cwd or root, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def rows(root, rel):
    with open(Path(root) / rel, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def pending(root, kind):
    return next((a for a in rows(root, "data/approvals.csv")
                 if a["approval_type"] == kind and a["status"] == "Pending"), None)


def decide(root, a, reason, *extra):
    return tower(root, "decide", a["approval_id"], "--decision", "approve", "--approver", a["approver_name"],
                 "--reason", reason, *extra)


def overlay(root, week):
    """Copy the files of snapshots/week_N that differ from week_26. Never touches approvals.csv,
    decision_log.csv or the register, which do not change between snapshots."""
    changed = []
    for f in sorted((SNAP / f"week_{week:02d}").rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(SNAP / f"week_{week:02d}")
        base = SNAP / "week_26" / rel
        if base.is_file() and base.read_bytes() == f.read_bytes():
            continue
        assert rel.name not in ("approvals.csv", "decision_log.csv", "use_case_register.csv"), rel
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        if rel.as_posix() == "data/config.json":
            # T41 F2: only as_of_date moves on; the project's own config edits are kept.
            cfg = (root / rel).read_text(encoding="utf-8")
            new = json.loads(f.read_text(encoding="utf-8"))["as_of_date"]
            cfg, n = re.subn(r'("as_of_date":\s*")[^"]*(")', lambda m: m.group(1) + new + m.group(2), cfg)
            assert n == 1, "as_of_date not found in the project config"
            (root / rel).write_text(cfg, encoding="utf-8", newline="")
            changed.append(rel.as_posix())
            continue
        shutil.copy2(f, root / rel)
        changed.append(rel.as_posix())
    return changed


def pack_steps(root, week, session, wait, rec):
    rc, out = tower(root, "check")
    rec["load"] = out.strip().splitlines()[-1] if out.strip() else ""
    rc, out = tower(root, "route-v2", REQUEST)
    rec["route"] = out.strip().splitlines()[0] if out.strip() else ""
    rc, out = tower(root, "pack-v2", "--week", week, "--session", session, "--wait-seconds", wait)
    rec["pack_exit"], rec["pack_console"] = rc, out
    rec["run_id"] = (re.search(r"RUN-[0-9a-f]{12}", out) or [""])[0]
    rc, out = tower(root, str(root), script=str(PROJECT / "tests" / "check_steering_run_v2.py"), cwd=PROJECT)
    rec["checker_exit"] = rc
    rec["checker"] = (re.search(r"\d+ of \d+ checks pass", out) or ["no result line"])[0]
    rec["checker_fails"] = [l for l in out.splitlines() if "FAIL" in l]
    if rec["run_id"]:
        rc, out = tower(root, "cost", rec["run_id"])
        rec["cost"] = out
    runs = sorted((root / "runs").glob("*/pack_run.json"), key=lambda p: p.stat().st_mtime)
    if runs:
        week_pack_steps_from_record(json.loads(runs[-1].read_text(encoding="utf-8")), rec, root)


def week_pack_steps_from_record(r, rec, root):
    if True:
        rec["pack_status"] = r.get("status")
        rec["outcomes"] = [{k: o.get(k) for k in ("menu_id", "slots", "status", "usable")}
                           for o in r.get("outcomes") or []]
        rv = r.get("review") or {}
        rec["review"] = {"status": rv.get("status"), "verdicts": rv.get("verdicts"), "rounds": rv.get("rounds")}
        ps = r.get("plan_stage") or {}
        rec["plan_status"] = (r.get("plan_result") or {}).get("status")
        review_file = root / ps.get("record_path", "-") if isinstance(ps, dict) else None
        if review_file and review_file.is_file():
            pr = json.loads(review_file.read_text(encoding="utf-8"))
            rec["plan_verdicts"] = pr.get("verdicts") or [v.get("verdict") for v in pr.get("reviews", []) if isinstance(v, dict)]
        rec["figures_checked"], rec["pack_problems"] = r.get("figures_checked"), r.get("problems")
        cost = (r.get("cost") or {}).get("rows") or []
        rec["role_runs"] = len(r.get("role_runs") or {})
        rec["steps"] = sum(x.get("steps") or 0 for x in cost)
        rec["est_tokens"] = sum((x.get("tokens_in") or 0) + (x.get("tokens_out") or 0) for x in cost)
        rec["run_statuses"] = {x["role"]: x.get("status") for x in cost}
        rec["decisions_raised"] = len(((r.get("decisions") or {}).get("needed")) or [])


def cmd_init(a):
    p = Path(a.project)
    if p.exists():
        raise SystemExit(f"{p} exists; one continuous run only")
    shutil.move(str(make_project(prefix="t41_weeks_", config_edit=config_edit)), str(p))
    print(f"project {p}")


def cmd_week(a):
    root, week, out = Path(a.project), int(a.week), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rec = {"week": week, "mode": "agent-session check (Haiku sub-agents), not a live run"}
    if a.record_only:
        # Harness recovery (T41 incident): the driver crashed after the pack, approvals and triage.
        # Rebuild the record from files; no model call, no approval, no triage is repeated.
        rec["recovered_after_driver_crash"] = True
        runs = sorted((root / "runs").glob("*/pack_run.json"), key=lambda p: p.stat().st_mtime)
        r = json.loads(runs[-1].read_text(encoding="utf-8"))
        rec["run_id"], rec["pack_exit"] = r["pack_run_id"], "not recorded (driver crash)"
        rc, o = tower(root, str(root), script=str(PROJECT / "tests" / "check_steering_run_v2.py"), cwd=PROJECT)
        rec["checker_exit"] = rc
        rec["checker"] = (re.search(r"\d+ of \d+ checks pass", o) or ["no result line"])[0]
        rec["checker_fails"] = [l for l in o.splitlines() if "FAIL" in l]
        rec["load"] = tower(root, "check")[1].strip().splitlines()[-1]
        rec["approvals_this_run"] = [f"{x['approval_id']} {x['approval_type']} {x['status']} {x.get('approver_name','')}"
                                     for x in rows(root, "data/approvals.csv")]
        week_pack_steps_from_record(r, rec, root)
        log_before = None
    else:
        rec["overlay"] = overlay(root, week) if week != 26 else []
    if not a.record_only:
        rc, o = tower(root, "label", "--week", week, "--from-planted")
        rec["labels"] = o.strip().splitlines()[-1] if o.strip() else f"exit {rc}"
        log_before = len(rows(root, "data/decision_log.csv"))
        pack_steps(root, week, a.session, a.wait_seconds, rec)
        week_after_pack(root, week, rec)
    week_close(root, week, out, rec, log_before)


def week_after_pack(root, week, rec):

    a5 = pending(root, "A5")
    if a5:
        # The approver reads the Finance rate from the source (tower.py adoption), as A5 requires.
        rc, o = tower(root, "adoption", "--json")
        fin = next(g for g in json.loads(o[o.index("{"):])["usage"]["groups"] if g["group"] == "Finance")
        rc, o = decide(root, a5, "Figures checked against the adoption table before sharing", "--checked",
                       f"Finance weekly active rate {fin['latest_rate_pct']} on the page matches the adoption summary")
        rec["A5"] = f"{a5['approval_id']} by {a5['approver_name']}: exit {rc}" + (f" {o.strip()[-200:]}" if rc else "")
    else:
        rec["A5"] = "no A5 raised"

    rec["triage"] = []
    events = rows(root, "data_v2/events.csv")
    subs = {r["submission_id"]: r for r in rows(root, "data_v2/idea_submissions.csv")}
    for ev in events:
        if ev["type"] != "new_idea" or int(ev["week_no"]) != week or ev["reference"] not in subs:
            continue
        sub = subs[ev["reference"]]
        rc, o = tower(root, "intake", "start")
        draft = (re.search(r"Draft started: (\S+)", o) or ["", ""])[1]
        t = {"submission": ev["reference"], "draft": draft, "set_failures": []}
        answers = {k: sub[k] for k in ("title", "description", "proposer_role", "function", "data_types",
                                       "client_data", "personal_data", "special_category", "automated_decision",
                                       "people_decision", "monitoring", "regulated_output", "external_publication",
                                       "client_facing", "vendor", "vendor_status", "human_review", "autonomy",
                                       "scale", "people_told")}
        answers["proposer_name"] = PROPOSER
        for field, value in answers.items():
            rc, o = tower(root, "intake", "set", draft, field, value)
            if rc:
                t["set_failures"].append(f"{field}: {o.strip()[-160:]}")
        rc, o = tower(root, "intake", "summary", draft)        # the proposer sees the summary first
        rc, o = tower(root, "triage", draft, "--confirmed")
        t["triage"] = o.strip()[-400:]
        t["tier"] = (re.search(r"\b(Green|Amber|Red|Not permitted)\b", o) or [""])[0]
        for kind, reason in (("A1", "Owner content with the conditions"), ("A2", "Assessment scope agreed")):
            ap = pending(root, kind)
            if ap:
                rc, o = decide(root, ap, reason)
                t[kind] = f"{ap['approval_id']} by {ap['approver_name']}: exit {rc}"
        rec["triage"].append(t)

    a3 = pending(root, "A3")
    if a3:
        rc, o = decide(root, a3, "Plan matches the evidence pack")
        rec["A3"] = f"{a3['approval_id']} by {a3['approver_name']}: exit {rc}"
        rec["plan_approved_week"] = week
        a4 = pending(root, "A4")
        if a4:
            rc, o = decide(root, a4, "Messages are honest about job security")
            rec["A4"] = f"{a4['approval_id']} by {a4['approver_name']}: exit {rc}"



def week_close(root, week, out, rec, log_before):
    # B2: the follow-up is due four weeks after a plan was approved; earlier weeks only say so.
    approved = [json.loads(p.read_text(encoding="utf-8")).get("plan_approved_week") for p in out.glob("week_*.json")]
    approved = sorted({w for w in approved + [rec.get("plan_approved_week")] if w and w <= week})
    rec["follow_up"] = []
    for w in approved:
        if week - w < FOLLOW_UP_WEEKS:
            rec["follow_up"].append(f"plan approved week {w}: not yet due (due week {w + FOLLOW_UP_WEEKS})")
        else:
            rc, o = tower(root, "follow-up", "--function", "Finance", "--approval-week", w,
                          "--data", SNAP / f"week_{week:02d}")
            rec["follow_up"].append(o.strip()[-600:])
    if not approved:
        rec["follow_up"].append("no plan approved yet in this run: nothing due")

    rc, o = tower(root, "log", "verify")
    rec["log_verify"] = o.strip().splitlines()[-1] if o.strip() else f"exit {rc}"
    rec["log_verify_exit"] = rc
    rec["log_rows"] = len(rows(root, "data/decision_log.csv"))
    if log_before is not None:
        rec["log_rows_added"] = rec["log_rows"] - log_before
    (out / f"week_{week}.json").write_text(json.dumps(rec, indent=2), encoding="utf-8")
    (out / f"week_{week}_console.txt").write_text(rec.get("pack_console", ""), encoding="utf-8")
    print(json.dumps({k: v for k, v in rec.items() if k not in ("pack_console", "cost")}, indent=1))


def org_config(org):
    path = org / "data" / "config_v2.json"
    c = json.loads(path.read_text(encoding="utf-8"))
    config_edit(c)
    path.write_text(json.dumps(c, indent=2) + "\n", encoding="utf-8")


def cmd_pack(a):
    org, out = Path(a.org), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    org_config(org)
    rec = {"org": org.name, "week": 26, "mode": "agent-session check (Haiku sub-agents), not a live run"}
    pack_steps(org, 26, a.session, a.wait_seconds, rec)
    (out / f"{org.name}_pack.json").write_text(json.dumps(rec, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in rec.items() if k not in ("pack_console", "cost")}, indent=1))


def cmd_investigate(a):
    org, out = Path(a.org).resolve(), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    org_config(org)
    sys.path.insert(0, str(org))
    for m in [m for m in sys.modules if m.split(".")[0] in ("core", "tools")]:
        del sys.modules[m]
    from core import flags, runtime
    from core.investigation import investigate
    from tools.session_client import FileClient
    top = flags.build_flags(org).get("top_issue") or {}
    rec = {"org": org.name, "menu_id": "M1", "function": top.get("function"),
           "mode": "agent-session check (Haiku sub-agent), not a live run"}
    if top.get("function") and a.record_only:
        # Rebuild from the run's own saved files; no model step is repeated (T41 B4 driver crash).
        runs = [p.parent for p in (org / "runs").glob("*/investigation.json")
                if json.loads((p.parent / "summary.json").read_text(encoding="utf-8")).get("parent_run_id") is None]
        rec["record_only"] = f"rebuilt from saved run files; {len(runs)} unparented investigator run(s) found"
        d = max(runs, key=lambda p: (p / "investigation.json").stat().st_mtime)
        inv = json.loads((d / "investigation.json").read_text(encoding="utf-8"))
        sm = json.loads((d / "summary.json").read_text(encoding="utf-8"))
        rec.update(status=inv["status"], problems=inv["problems"], run_id=sm["run_id"], steps=sm["steps"],
                   tokens_in=sm.get("tokens_in"), tokens_out=sm.get("tokens_out"), stop=sm.get("stop_reason"),
                   error=sm.get("error_type"), question=inv["question"], facts=len(inv["facts"]),
                   hypotheses=(inv["report"] or {}).get("hypotheses"))
    elif top.get("function"):
        config = runtime.load_config_v2(org)
        client = FileClient(a.session, wait_seconds=float(a.wait_seconds),
                            blocked_names=runtime.blocked_names(org))
        res = investigate("M1", {"function": top["function"]}, client=client, project_dir=org)
        run = res["run"]
        rec.update(status=res["status"], problems=res["problems"], run_id=run.run_id, steps=run.steps,
                   tokens_in=run.tokens_in, tokens_out=run.tokens_out, stop=run.stop_reason,
                   error=run.error_type, facts=len(res["ledger"].facts),
                   hypotheses=(res["report"] or {}).get("hypotheses") if res.get("report") else None)
    (out / f"{org.name}_investigator.json").write_text(json.dumps(rec, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: rec.get(k) for k in ("org", "function", "status", "problems", "steps")}, default=str))


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init")
    s.add_argument("--project", required=True)
    for name in ("week", "pack", "investigate"):
        s = sub.add_parser(name)
        s.add_argument("--project" if name == "week" else "--org", required=True)
        s.add_argument("--session", required=True)
        s.add_argument("--out", required=True)
        s.add_argument("--wait-seconds", default="3000")
        if name != "pack":
            s.add_argument("--record-only", action="store_true")
        if name == "week":
            s.add_argument("--week", required=True)
    a = ap.parse_args(argv)
    {"init": cmd_init, "week": cmd_week, "pack": cmd_pack, "investigate": cmd_investigate}[a.cmd](a)


if __name__ == "__main__":
    main()
