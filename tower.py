"""
tower.py - the one command-line entry point for the AI Adoption Control Tower.

Commands available so far (T08 to T13). A later task adds request (A6 to A8).

  Chief of Staff (T13):
    python tower.py route "REQUEST"       match a request to the fixed routing table
                                          (route, clarify or refuse); logs a Routing row
    python tower.py decisions             what needs a decision (route R2)
    python tower.py pack start            run route R1's handlers in order; prints RUN-...
    python tower.py pack draft RUN-... --narrative FILE
                                          build the one-page pack and show every check
    python tower.py pack submit RUN-... --narrative FILE
                                          check, freeze as outputs/steering/SP-nnnn.md and
                                          raise approval A5 (programme lead)

    python tower.py check                 check every data file (same as load_data.py)
  Intake and Triage (T09) - run by the agent or a person:
    python tower.py intake questions      list every intake question, in order
    python tower.py intake start [IDEA-0014]
                                          start a draft (pre-filled from the backlog if an
                                          idea ID is given); prints the draft's file name
    python tower.py intake set DRAFT FIELD VALUE
                                          record one answer (checked against allowed values)
    python tower.py intake summary DRAFT  show the "check your answers" summary (no tier)
    python tower.py triage DRAFT --confirmed [--request "..."]
                                          after the proposer confirms: apply the rules and
                                          write the register, answers, approval request and log
    python tower.py pending               list approvals waiting for a decision, oldest first
    python tower.py show APR-0001         the approval card: evidence first, then the rules'
                                          recommendation

  Run only by a person, never by an agent:
    python tower.py decide APR-0001 --decision approve|reject --approver "Name" --reason "..."
          A5 (steering pack) also needs --checked "which figure you checked, and whether it matched"

    python tower.py log show [N]          show the last N Decision Log rows (default 10)
    python tower.py log verify            recalculate the Decision Log's fingerprint chain
                                          and print the row count and latest fingerprint
    python tower.py log selftest          write a test row to a COPY of the log and read it back
    python tower.py value-risk            numbers behind the Value and risk card (T12)
    python tower.py adoption [--json]     numbers behind the Adoption summary card (T10);
                                          also --roles FUNCTION, --sensitivity, --log
          options: --json  print the full result as JSON (what Claude writes the card from)
                   --log   also append one Recommendation row to the Decision Log
  Change and Enablement (T11):
    python tower.py pathway Finance       the learning pathway (Bronze, Silver or Gold) and its rule
    python tower.py change Finance [--roles "Manager,Senior"] [--notes "..."] [--json]
                                          the evidence pack the plan is drafted from
    python tower.py change check PLAN.md  check a drafted plan against its evidence pack
    python tower.py change submit PLAN.md check, freeze and raise approval A3 (programme lead);
                                          A4 (function lead, messages) follows if A3 is approved
  Version 2 runtime (T33) - see RUNTIME.md:
    python tower.py run ping              one small live call: checks the API key works
    python tower.py run demo ["QUESTION"] run the two-tool demo agent live; leaves a trace in runs/
    python tower.py replay RUN-...        re-run a saved run with no key and no network; compare
    python tower.py trace show RUN-...    the trace as a readable table (also: trace list)
    python tower.py trace purge [--confirm]
                                          trace content older than the retention period
    python tower.py cost RUN-...          tokens, seconds, model calls; money only from a
                                          confirmed price in data/config_v2.json
  Chief of Staff version 2 (T37):
    python tower.py route-v2 "REQUEST"    route with data/routing_v2.csv (refuses until approved, A8)
    python tower.py pack-v2 --week 26 [--session DIR] [--wait-seconds N]
                                          the whole v2 pack run; --session uses file-backed agent
                                          answers (an agent-session check, not a live run)
    python tower.py pack-v2 submit RUN-...
                                          raise A5 for a held pack after the cause is recorded
    python tower.py replay RUN-...        for a pack run: replay it from saved responses (the plan
                                          stage is taken from the saved record); otherwise as above
    python tower.py cost RUN-...          for a pack run: the pack cost table; otherwise as above
    python tower.py show APR-...          for a v2 pack's A5: the card, with any review findings first
    Run only by the system owner, never by an agent:
    python tower.py incident record RUN-... --cause "..."
                                          release the A5 hold on a pack whose figures disagreed

Standard-library Python only.
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

import load_data
from core import approvals, decision_log, intake, value_risk
from core.store import StoreError
from core.triage import TriageError, load_rules

USAGE = __doc__.split("Standard-library")[0]


def show(n):
    ok, message = decision_log.verify_chain(decision_log.ensure_log())
    if not ok:
        print("WARNING: the Decision Log fails verification, so these rows cannot be trusted.")
        print("  " + message + "\n")
    rows = decision_log.read_log()
    if not rows:
        print("The Decision Log is empty (header row only).")
        return 0
    for r in rows[-n:]:
        print(f"{r['log_id']}  {r['timestamp']}  {r['entry_type']:<14} {r['agent']}")
        print(f"    request:        {r['request']}")
        if r["item_ref"]:
            print(f"    item:           {r['item_ref']}")
        if r["recommendation"]:
            print(f"    recommendation: {r['recommendation']}")
        if r["evidence"]:
            print(f"    evidence:       {r['evidence']}")
        print(f"    human decision: {r['human_decision']}"
              + (f" by {r['approver']}" if r["approver"] else ""))
        if r["reason"]:
            print(f"    reason:         {r['reason']}")
        print(f"    rules version:  {r['rules_version']}")
    return 0


def selftest():
    """Round trip on a throwaway copy, so the real append-only log stays clean."""
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "decision_log.csv"
        shutil.copyfile(decision_log.ensure_log(), copy)
        written = decision_log.append_entry(
            request="Data layer self-test: write one row and read it back",
            agent="Data layer check", entry_type="Routing", human_decision="n/a",
            recommendation="No action - test row", evidence="tower.py log selftest",
            path=copy)
        print(f"Wrote {written['log_id']} to a temporary copy of the log.")
        back = decision_log.find_entry(written["log_id"], path=copy)
        same = back == written
        print(f"Read it back: {'identical' if same else 'DIFFERENT'} "
              f"({len(back) if back else 0} columns)")
        ok, message = decision_log.verify_chain(copy)
        print(f"Chain check on the copy: {message}")
        print("Real log untouched: the copy is deleted now.")
        return 0 if (same and ok) else 1


def value_risk_command(options):
    unknown = [o for o in options if o not in ("--json", "--log")]
    if unknown:
        print("Unknown option(s): " + " ".join(unknown) + "\n" + USAGE)
        return 2
    try:
        report = value_risk.build_report()
    except value_risk.ValueRiskError as e:
        print("STOPPED: " + str(e))
        return 1
    if "--json" in options:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        value_risk.print_report(report)
    if "--log" in options:
        row = value_risk.log_report(report)
        print(f"\nLogged {row['log_id']} (Recommendation, Pending) to the Decision Log.")
    return 0


def option(args, name):
    """Value after --name, or None. Values may contain spaces if quoted."""
    if name in args:
        i = args.index(name)
        if i + 1 < len(args) and not args[i + 1].startswith("--"):
            return args[i + 1]
    return None


def draft_path(name):
    """Accept a bare draft name (IDEA-0014 or IDEA-0014.json) or a path."""
    p = Path(name)
    if p.exists():
        return p
    p = intake.drafts_dir() / (name if name.endswith(".json") else name + ".json")
    return p


def intake_command(args):
    rules = load_rules()
    if args[:1] == ["questions"]:
        for n, q in enumerate(intake.question_list(rules), start=1):
            allowed = f"  [{'; '.join(q['allowed'])}]" if q.get("allowed") else ""
            print(f"{n:>2}. {q['field']}: {q['question']}{allowed}")
        return 0
    if args[:1] == ["start"]:
        path = intake.start_draft(rules, args[1] if len(args) > 1 else None)
        draft = intake.load_draft(path)
        todo = [q["field"] for q in intake.question_list(rules) if draft["answers"].get(q["field"]) in (None, "", [])]
        print(f"Draft started: {path.stem}")
        if draft["prefilled_from_backlog"]:
            print("Pre-filled from the backlog (proposer must confirm): " + ", ".join(draft["prefilled_from_backlog"]))
        print("Still to ask: " + (", ".join(todo) or "nothing"))
        return 0
    if args[:1] == ["set"] and len(args) >= 4:
        intake.set_answer(draft_path(args[1]), rules, args[2], " ".join(args[3:]))
        draft = intake.load_draft(draft_path(args[1]))
        print(f"Recorded {args[2]}: {intake.label(args[2], draft['answers'][args[2]])}")
        return 0
    if args[:1] == ["summary"] and len(args) == 2:
        draft = intake.mark_summary_shown(draft_path(args[1]), rules)
        print("CHECK YOUR ANSWERS (the risk tier is worked out only after you confirm)\n")
        print(intake.summary(rules, draft))
        issues = intake.problems(rules, draft["answers"])
        print("\nReady to confirm." if not issues else "\nNOT READY:\n  - " + "\n  - ".join(issues))
        return 0 if not issues else 1
    print(USAGE)
    return 2


def print_triage(out):
    r = out["result"]
    print(f"TRIAGE CARD  {out['use_case_id']} ({out['idea_id']})  rules version {r['rules_version']}")
    print(f"Tier: {r['tier']} - {r['tier_meaning']}")
    print(f"Route: {r['route']}")
    print("Why (one line per rule that fired):")
    for x in r["reasons"]:
        print(f"  - {x['rule']}: {x['reason']}")
    if r["conditions"]:
        print("Conditions if approved (owner):")
        for c in r["conditions"]:
            print(f"  - {c['id']} ({c['owner_role']}): {c['text']}")
    if r["redesign_needed"]:
        print("What would need to change (redesign):")
        for x in r["redesign_needed"]:
            print(f"  - {x}")
    if out["flags"]:
        print("Flagged for the owner (monitoring only, tier unchanged): " + ", ".join(out["flags"]))
    print(f"Status: Proposed. Approval {out['approval_id']} (A1) sent to "
          f"{out['approver_name']}, {out['approver_role']}."
          + (" A2 (Data Protection Officer) follows if A1 is approved." if r["tier"] == "Red" else ""))
    if r["tier"] == "Not permitted":
        print(f"This cannot be approved as designed. {out['approver_name']} records the return "
              "for redesign by rejecting the approval.")
    print("The tier was set by the rules, not by the agent. It changes only if the confirmed "
          "answers change or an approved rules change (A8).")


def chief_of_staff_command(args):
    from core import pack, router
    try:
        if args[:1] == ["route"] and len(args) >= 2:
            result = router.route(" ".join(args[1:]))
            row = router.log_route(result)
            print(f"{result['status'].upper()}: {result['message']}")
            if result["status"] == "route" and "steering_pack" in result["handlers"]:
                print("Run one command; it calls the handlers in this fixed order itself:")
                print("  python tower.py pack start")
            elif result["status"] == "route":
                print("Handlers, in this fixed order (run each; do not add, skip or reorder):")
                for n, c in enumerate(result["commands"], start=1):
                    print(f"  {n}. {c}")
                print(f"Needs approval: {result['needs_approval']}")
            print(f"Logged {row['log_id']} (Routing). Matched: {', '.join(result['matched']) or 'nothing'}.")
            return 0
        if args[:1] == ["decisions"]:
            print(pack.decisions_list())
            return 0
        if args[:2] == ["pack", "start"]:
            run = pack.start()
            s = run["sections"]
            print(f"STEERING PACK RUN {run['run_id']} - synthetic data")
            for name in ("adoption", "value_risk", "change"):
                sec = s.get(name, {})
                print(f"  {name:<11} {sec.get('status')}" + (f" - {sec.get('reason')}" if sec.get("reason") else ""))
            issue = s.get("top_issue")
            ch = (s.get("change") or {}).get("data") or {}
            if issue:
                print(f"Top issue by rule: {issue['function']} ({issue['status']}, "
                      f"{issue['points_below_target']} points below target).")
            if ch.get("pack_id"):
                print(f"Next: Change and Enablement drafts the plan from {ch['pack_id']} "
                      f"(agents/change-enablement/instructions.md), checks and submits it (A3).")
            elif ch.get("reason"):
                print(ch["reason"])
            print(f"Then write the narrative file and run: python tower.py pack draft {run['run_id']} "
                  "--narrative FILE")
            print(f"Saved {pack.RUN_DIR.as_posix()}/{run['run_id']}.json")
            return 0
        if args[:2] in (["pack", "draft"], ["pack", "submit"]) and len(args) >= 3:
            narrative = option(args, "--narrative")
            if not narrative:
                print("Give the narrative file: --narrative FILE")
                return 2
            if args[1] == "draft":
                out = pack.build(args[2], narrative)
                print(out["text"])
                blocking = pack.blocking(out["problems"])
                print(("CHECKS: PASS" if not blocking else "CHECKS: FAIL\n  - " + "\n  - ".join(blocking))
                      + f" ({out['figures_checked']} figures checked for provenance)")
                for w in out["problems"]:
                    if w not in blocking:
                        print("  " + w)
                print(f"Draft preview saved to {out['draft'].relative_to(pack.PROJECT_DIR).as_posix()} "
                      "(not submitted)")
                return 0 if not blocking else 1
            out = pack.submit(args[2], narrative)
            print(f"Submitted {out['sp_id']} ({out['file'].relative_to(pack.PROJECT_DIR).as_posix()}), "
                  f"fingerprint {out['fingerprint'][:12]}.")
            print(f"Approval {out['approval_id']} (A5) sent to {out['approver']}, Programme lead. "
                  "Nothing has been shared.")
            for w in out["warnings"]:
                print("  " + w)
            return 0
    except (pack.PackError, router.RoutingError) as e:
        print("STOPPED: " + str(e))
        return 1
    print(USAGE)
    return 2


def main(args):
    if args[:1] == ["intake"]:
        return intake_command(args[1:])
    if args[:1] == ["triage"] and len(args) >= 2:
        out = approvals.commit_triage(
            draft_path(args[1]), confirmed="--confirmed" in args,
            request=option(args, "--request") or "Triage this idea")
        print_triage(out)
        return 0
    if args[:1] == ["pending"]:
        rows = approvals.pending()
        if not rows:
            print("Nothing is waiting for a decision.")
        tiers = approvals.register_tiers()
        for r in rows:
            note = ""
            if r["approval_type"] == "A1" and tiers.get(r["item_ref"]) == "Red":
                note = "  [Red: A2 to the Data Protection Officer follows]"
            print(f"{r['approval_id']}  {r['created']}  {r['approval_type']}  {r['item_ref']:<8} "
                  f"waiting for {r['approver_name']} ({r['approver_role']}){note}")
        return 0
    if args[:1] in (["route-v2"], ["pack-v2"], ["incident"]):   # T37 Chief of Staff v2
        from core import pack_run
        return pack_run.main(args)
    if args[:1] == ["show"] and len(args) == 2:                  # T37: a v2 pack's A5 card
        from core import pack_run
        if pack_run.stored_review(args[1]) is not None:
            print(pack_run.card(args[1]))
            return 0
    if args[:1] in (["replay"], ["cost"]) and len(args) == 2:    # T37: a pack run, else runtime_cli below
        from core import pack_run
        if pack_run.is_pack_run(args[1]):
            return pack_run.main(args)
    if args[:1] == ["show"] and len(args) == 2:
        print(approvals.card(args[1]))
        return 0
    if args[:1] == ["decide"] and len(args) >= 2:
        changes = approvals.decide(args[1], option(args, "--decision"), option(args, "--approver"),
                                   option(args, "--reason"), checked=option(args, "--checked"))
        print(f"Recorded. {args[1]}: " + "; ".join(changes))
        return 0
    if args[:1] == ["check"]:
        return 0 if load_data.run() else 1
    if args[:2] == ["log", "show"]:
        n = int(args[2]) if len(args) > 2 and args[2].isdigit() and int(args[2]) > 0 else 10
        return show(n)
    if args[:2] == ["log", "verify"]:
        ok, message = decision_log.verify_chain(decision_log.ensure_log())
        print(("PASS  " if ok else "FAIL  ") + message)
        return 0 if ok else 1
    if args[:2] == ["log", "selftest"]:
        return selftest()
    if args[:1] == ["value-risk"]:
        return value_risk_command(args[1:])
    if args[:1] in (["change"], ["pathway"]):       # T11 Change and Enablement
        from core import change_cli
        return change_cli.main(args)
    if args[:1] in (["route"], ["decisions"], ["pack"]):   # T13 Chief of Staff
        return chief_of_staff_command(args)
    if args[:1] in (["run"], ["replay"], ["trace"], ["cost"]):   # T33 runtime
        from core import runtime_cli
        return runtime_cli.main(args)
    if args[:1] in (["investigate"], ["label"], ["follow-up"]):   # T34 Investigator
        import importlib
        name = {"investigate": "investigation", "label": "labelling", "follow-up": "follow_up"}[args[0]]
        return importlib.import_module("core." + name).main(args)
    if args[:1] == ["adoption"]:                    # T10 Adoption Analyst
        from core import adoption_cli
        return adoption_cli.main(args[1:])
    print(USAGE)
    return 2


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(errors="replace")    # never crash on unusual characters
    except AttributeError:
        pass
    try:
        sys.exit(main(sys.argv[1:]))
    except BrokenPipeError:                         # output piped to head or more: not an error
        try:
            sys.stdout = open(__import__("os").devnull, "w")
        finally:
            sys.exit(0)
    except (decision_log.LogError, approvals.ApprovalError, intake.IntakeError,
            TriageError, StoreError, OSError) as e:
        print("STOPPED: " + str(e))
        sys.exit(1)
