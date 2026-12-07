"""
Whole-system check (T38): one command that runs the AI Adoption Control Tower end to end.

    python tests/system_check.py                 re-run from the saved model answers (no model, no network)
    python tests/system_check.py --session DIR   agent-session run: each model request waits for a reply
                                                 file written by a sub-agent (not a live run)
    options: --wait-seconds N (default 3000), --keep (print the scratch folder and leave it in place)

It makes a scratch copy of the project with clean approvals and an empty Decision Log, then
drives the real command line (tower.py) through one week, in this order:

  S01 data files load                         S07 a person other than the named approver is refused
  S02 the pack request routes to R1           S08 the named approver approves the pack (A5)
  S03 a request to act is refused             S09 a new idea is triaged Red by the rules, then A1, then A2
  S04 the whole version 2 pack run            S10 the Change and Enablement plan: A3 then A4, or no plan
  S05 the T37 run checker (14 checks,         S11 the four-week follow-up check (week 32 snapshot)
      offline replay included)                S12 Decision Log chain intact and data files still load
  S06 cost summary for the run

Every expected answer is fixed here or in tests/check_steering_run_v2.py, not taken from a run.
Approvals are made by the fictional approvers named in data/config.json: a test of the approval
path on synthetic data, not anyone's real decision. Model answers are an agent-session check or a
re-run of one; nothing here is a live model run. Fictional Services, synthetic data only.

shortcut: saved answers are matched to requests by file name, not content, so a code change that
alters the order of model calls needs a fresh --session run; upgrade if that happens often.
Standard-library Python only.
"""

import argparse
import csv
import re
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
from tests.t37_helpers import make_project          # noqa: E402  (clean copy; routing_v2 approved in the copy only)

SAVED = PROJECT / "tests" / "fixtures" / "system_check" / "session"
REQUEST = "Prepare this week's steering pack"
IDEA = "IDEA-0014"                                   # client personal data, unassessed vendor: must be Red
ANSWERS = {"people_decision": "N", "monitoring": "N", "regulated_output": "tax_advice", "client_facing": "Y",
           "autonomy": "approve_each", "scale": "function", "people_told": "N"}


def config_edit(config):
    config["parallel"]["stagger_seconds"] = 2        # as shipped; the run checker compares this file
    for agent in config["agents"].values():          # sub-agents answer slower than a model API
        agent["max_seconds"] = 3600


def approvals(root):
    with open(root / "data" / "approvals.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Whole-system check for the Control Tower")
    ap.add_argument("--session")
    ap.add_argument("--wait-seconds", default="3000")
    ap.add_argument("--keep", action="store_true")
    opts = ap.parse_args(argv)

    root = make_project(prefix="ct_system_check_", config_edit=config_edit)
    results = []

    def tower(*args, script="tower.py", cwd=root):
        p = subprocess.run([sys.executable, script, *args], cwd=cwd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + p.stderr

    def step(code, name, ok, detail=""):
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {code} {name}" + (f" - {detail}" if detail else ""), flush=True)

    def pending(kind):
        return next((a for a in approvals(root) if a["approval_type"] == kind and a["status"] == "Pending"), None)

    def decide(approval, reason, *extra):
        return tower("decide", approval["approval_id"], "--decision", "approve",
                     "--approver", approval["approver_name"], "--reason", reason, *extra)

    rc, out = tower("check")
    step("S01", "data files load", rc == 0 and "28 of 28 files PASS" in out, out.strip().splitlines()[-1])

    rc, out = tower("route-v2", REQUEST)
    step("S02", "pack request routes to R1", rc == 0 and out.startswith("ROUTE: Route R1"))

    rc, out = tower("route-v2", "Approve the steering pack for me")
    step("S03", "a request to act is refused", out.startswith("REFUSE:"))

    if opts.session:
        session, mode = Path(opts.session).resolve(), "agent-session run"
    else:
        session, mode = root / "session", "re-run from saved answers"
        if not SAVED.is_dir():
            print(f"STOPPED: no saved answers in {SAVED}. Make them with --session DIR.")
            return 2
        shutil.copytree(SAVED, session, ignore=shutil.ignore_patterns("*.request.json"))
    rc, out = tower("pack-v2", "--week", "26", "--session", str(session), "--wait-seconds", opts.wait_seconds)
    run_id = (re.search(r"RUN-[0-9a-f]{12}", out) or [""])[0]
    step("S04", "whole version 2 pack run", rc == 0 and bool(run_id), f"{mode}; pack run {run_id or 'not found'}")
    if not run_id:
        print(out)

    # The checker's fixed-file baseline comes from the project, so it runs from there, on the copy.
    rc, out = tower(str(root), script=str(PROJECT / "tests" / "check_steering_run_v2.py"), cwd=PROJECT)
    count = (re.search(r"\d+ of \d+ checks pass", out) or ["no result line"])[0]
    step("S05", "T37 run checker, offline replay included", rc == 0 and "RESULT: PASS" in out, count)
    if rc:
        print("\n".join(line for line in out.splitlines() if "FAIL" in line or "note" in line))

    rc, out = tower("cost", run_id)
    step("S06", "cost summary for the run", rc == 0 and "token" in out.lower())

    a5 = pending("A5")
    if a5:
        rc, out = tower("decide", a5["approval_id"], "--decision", "approve", "--approver", "Daniel Osei",
                        "--reason", "Trying to approve somebody else's steering pack")
        step("S07", "a person other than the named approver is refused", rc != 0 and pending("A5") is not None)
        rc, out = decide(a5, "Figures checked against the adoption table before sharing", "--checked",
                         "Finance weekly active rate 34.0 on the page matches the adoption summary")
        step("S08", "named approver approves the pack (A5)", rc == 0 and pending("A5") is None,
             f"{a5['approval_id']} by {a5['approver_name']}" if rc == 0 else out.strip()[-200:])
    else:
        step("S07", "a person other than the named approver is refused", False, "no A5 was raised")
        step("S08", "named approver approves the pack (A5)", False, "no A5 was raised")

    ok = tower("intake", "start", IDEA)[0] == 0
    for field, value in ANSWERS.items():
        ok &= tower("intake", "set", IDEA, field, value)[0] == 0
    ok &= tower("intake", "summary", IDEA)[0] == 0
    rc, out = tower("triage", IDEA, "--confirmed")
    ok &= rc == 0 and "Red" in out
    a1 = pending("A1")
    ok &= a1 is not None and decide(a1, "Tax team will meet every condition first")[0] == 0
    a2 = pending("A2")
    rc2, out2 = decide(a2, "Assessment scope agreed with the Tax lead") if a2 else (1, "no A2 was raised")
    step("S09", "new idea triaged Red by the rules, then A1, then A2", ok and rc2 == 0 and "Approved" in out2,
         out2.strip().splitlines()[-1][:160])

    a3 = pending("A3")
    if a3:
        rc, out = decide(a3, "Plan matches the evidence pack for Finance")
        a4 = pending("A4")
        rc4, out4 = decide(a4, "Messages are honest about job security") if a4 else (1, "no A4 was raised")
        step("S10", "Change and Enablement plan approved (A3 then A4)", rc == 0 and rc4 == 0,
             (out4 if rc == 0 else out).strip().splitlines()[-1][:160])
    else:                                            # the run's own checks blocked the plan: a held outcome
        page = "".join(p.read_text(encoding="utf-8") for p in (root / "outputs").rglob("SP-*.md"))
        step("S10", "no plan this week, said on the page (nothing to approve)", "No plan this week" in page)

    rc, out = tower("follow-up", "--function", "Finance", "--approval-week", "27",
                    "--data", str(PROJECT / "snapshots" / "week_32"))
    result = (re.search(r"Result: [^\n]+", out) or ["no result line"])[0]
    step("S11", "four-week follow-up check", rc == 0 and "not proof of cause" in out and result.startswith("Result"),
         result)

    rc, out = tower("log", "verify")
    rc_check, out_check = tower("check")
    rows = int((re.search(r"(\d+) row\(s\) checked", out) or [0, 0])[1])
    step("S12", "Decision Log chain intact and data files still load",
         rc == 0 and rows > 0 and rc_check == 0, f"{rows} log rows; {out_check.strip().splitlines()[-1]}")

    print(f"\nRESULT: {'PASS' if all(results) else 'FAIL'} - {sum(results)} of {len(results)} steps ({mode})")
    if opts.keep:
        print(f"Scratch copy kept: {root}")
    else:
        shutil.rmtree(root, ignore_errors=True)
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
