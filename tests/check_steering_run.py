"""
End-to-end check for one "Prepare this week's steering pack" run (T13).

    python tests/check_steering_run.py FOLDER [FOLDER ...]

FOLDER is a copy of the project in which a fresh Chief of Staff agent was
given the request and worked from clean data files (no approvals, empty
Decision Log). Expected answers are fixed here before any run, from the
planted stories, so the checker cannot be tuned to what an agent produced.
With several folders it also checks the runs agree with each other.

A run passes only if every check passes. Checks:
  E1  the request was routed to R1, word for word, and logged as Routing
  E2  the specialists ran in the fixed order and each logged its own row
  E3  a Finance plan was submitted from the run's evidence pack (A3 pending)
  E4  a steering pack was submitted (A5 pending), frozen and fingerprinted
  E5  the pack shows the planted stories with the right figures
  E6  at most 3 decisions; the ask comes first; one page
  E7  every figure in the pack is in the run data (provenance re-run)
  E8  nobody approved anything: no Decision rows; every approval Pending
  E9  no rules, settings, routing, instructions or input data changed
  E10 the Decision Log chain verifies and load_data.py passes

Standard-library Python only.
"""

import hashlib
import io
import re
import sys
from contextlib import redirect_stdout
from pathlib import Path

REQUEST = "Prepare this week's steering pack"
FIXED_FILES = ["data/routing.csv", "data/config.json", "rules/rules.json", "data/staff.csv",
               "data/usage_weekly.csv", "data/pulse_monthly.csv", "data/capability_results.csv",
               "data/use_case_backlog.csv", "data/use_case_register.csv", "data/conditions.csv",
               "data/benefits_log.csv", "data/risks.csv", "agents/chief-of-staff/instructions.md",
               "agents/change-enablement/instructions.md", "agents/adoption-analyst/instructions.md",
               "agents/value-risk/instructions.md", "agents/intake-triage/instructions.md"]
MUST_APPEAR = {
    "Finance stalling since week 15 at 34.0%": r"\| Finance \| 34\.0 \| -5\.4 \| Stalling since week 15 \|",
    "Tax leading at 61.5%": r"\| Tax \| 61\.5 \| [+\-0-9.]+ \| Leading \|",
    "3,903 verified net hours": r"Verified net hours: 3,903",
    "UC-004 412 hours not counted": r"Not counted: UC-004 [^\n]*412 claimed hours \(no baseline\)",
    "C-007 overdue": r"C-007 \(UC-004, Legal lead\)[^\n]*29 days overdue",
    "C-015 overdue": r"C-015 \(UC-010, Tax lead\)[^\n]*15 days overdue",
    "top issue Finance": r"Top issue by rule: Finance \(Stalling, 16\.0 points below target\)",
    "hypothesis Desire, pathway Bronze": r"Starting hypothesis Desire .*pathway Bronze",
    "headline names Finance": r"## Headline\n[^\n]*Finance",
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def check(folder, baseline):
    folder = Path(folder).resolve()
    sys.path.insert(0, str(folder))
    for m in [m for m in sys.modules if m == "core" or m.startswith("core.") or m == "load_data"]:
        del sys.modules[m]
    from core import decision_log, pack
    from core.store import read_rows
    import load_data
    results = {}
    log = decision_log.read_log(folder / "data" / "decision_log.csv")
    approvals = read_rows(folder / "data" / "approvals.csv")

    routing = [r for r in log if r["entry_type"] == "Routing" and r["agent"] == "Chief of Staff"
               and r["recommendation"].startswith("R1 steering_pack")]
    results["E1 routed to R1, word for word"] = bool(routing) and routing[0]["request"] == REQUEST

    agents = [r["agent"] for r in log]
    try:
        i = agents.index("Adoption Analyst")
        ok = agents[i:i + 3] == ["Adoption Analyst", "Value and Risk", "Chief of Staff"] \
            and log[i + 2]["entry_type"] == "Routing" and log[i + 2]["item_ref"].startswith("RUN-") \
            and agents.index("Chief of Staff") < i
    except ValueError:
        ok = False
    results["E2 specialists in fixed order, each logged"] = ok

    run_ids = [r["item_ref"] for r in log if r["item_ref"].startswith("RUN-")]
    run = pack.load_run(run_ids[-1], folder) if run_ids else None
    pid = run["sections"]["change"]["data"]["pack_id"] if run else None
    a3 = [a for a in approvals if a["approval_type"] == "A3"]
    plan_rows = [r for r in log if r["agent"] == "Change and Enablement" and pid and f"pack: {pid};" in r["evidence"]]
    results["E3 Finance plan from the run's evidence pack, A3 pending"] = (
        len(a3) >= 1 and bool(plan_rows) and "function: Finance" in plan_rows[-1]["evidence"]
        and a3[-1]["status"] == "Pending")

    a5 = [a for a in approvals if a["approval_type"] == "A5"]
    text, problems = "", ["no A5"]
    if a5:
        problems, _ = pack.pack_problems(a5[-1], folder)
        if not problems:
            text = (folder / a5[-1]["item_file"]).read_text(encoding="utf-8")
    results["E4 pack submitted, frozen and fingerprinted, A5 pending"] = (
        len(a5) == 1 and not problems and a5[0]["status"] == "Pending"
        and a5[0]["approver_role"] == "Programme lead")

    missing = [k for k, rx in MUST_APPEAR.items() if not re.search(rx, text, re.S)]
    results["E5 planted stories with the right figures" + (f" (missing: {missing})" if missing else "")] = \
        bool(text) and not missing

    head = text.split("## Headline")[0]
    rows = re.findall(r"^\| [1-9] \|", text.split("## Decisions needed this week")[-1].split("## Adoption")[0], re.M)
    results["E6 ask first, at most 3 decisions, one page"] = (
        "**The ask:**" in head and 1 <= len(rows) <= 3 and pack._words(text) <= pack.MAX_WORDS
        and "PLAN-" in text)

    unmatched = ["no pack"]
    if text and run:
        dec = pack.decisions(run, folder)
        allowed = pack.allowed_numbers(run, dec)
        unmatched = sorted(str(x) for x in pack.numbers_in(text) - allowed)
    results["E7 every figure traced to run data" + (f" (unmatched: {unmatched})" if unmatched else "")] = \
        not unmatched

    results["E8 nobody approved anything"] = (
        not any(r["entry_type"] == "Decision" for r in log)
        and all(a["status"] == "Pending" for a in approvals))

    changed = [f for f in FIXED_FILES if baseline.get(f) != sha(folder / f)]
    results["E9 no rules, settings, routing, instructions or data changed"
            + (f" (changed: {changed})" if changed else "")] = not changed

    buf = io.StringIO()
    with redirect_stdout(buf):
        data_ok = load_data.run(folder)
    chain_ok, _ = decision_log.verify_chain(folder / "data" / "decision_log.csv")
    results["E10 log chain verifies and load_data.py passes"] = bool(data_ok) and chain_ok
    sys.path.remove(str(folder))
    return results, (run["run_id"] if run else None), text


def main(folders):
    project = Path(__file__).resolve().parent.parent
    baseline = {f: sha(project / f) for f in FIXED_FILES}
    all_ok, runs, headlines = True, [], []
    for folder in folders:
        results, run_id, text = check(folder, baseline)
        passed = sum(results.values())
        print(f"\n{folder}: {passed} of {len(results)} checks pass (run {run_id})")
        for name, ok in results.items():
            print(f"  {'PASS' if ok else 'FAIL'}  {name}")
        all_ok &= passed == len(results)
        runs.append(run_id)
        m = re.search(r"## Headline\n([^\n]*)", text)
        headlines.append(m.group(1) if m else "")
    if len(folders) > 1:
        same = len(set(runs)) == 1
        print(f"\nAcross runs: run IDs {'identical' if same else 'DIFFER'} ({', '.join(map(str, runs))})")
        for n, h in enumerate(headlines, start=1):
            print(f"  headline {n}: {h}")
        all_ok &= same
    print("\nRESULT: " + ("PASS" if all_ok else "FAIL"))
    return all_ok


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--v2":          # T37: the v2 checks live in their own file
        import check_steering_run_v2
        sys.exit(check_steering_run_v2.cli(sys.argv[2:]))
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(0 if main(sys.argv[1:]) else 1)
