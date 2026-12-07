"""
Triage commit, approval requests and human decisions (T09).

Three jobs:
  1. commit_triage(): after the proposer confirms their answers, apply the
     rules (core/triage.py - the only thing that sets a tier), then write the
     backlog row (new ideas), the register row with status Proposed, the
     stored answers, the A1 approval request and a Decision Log row.
  2. pending() and card(): what needs a decision, with the evidence shown
     before the recommendation (design spec 7.1, against automation bias).
  3. decide(): records a person's decision. Run only by a person, never by
     an agent. It refuses unless the approval is pending, the approver is the
     person named for the role in config.json, the approver did not propose
     the idea, and a reason is given in at least a few words.

Approval sequence (decision T09-D1). Green and Amber need A1 (the owner).
Red needs A1 and then A2 (the Data Protection Officer): A2 is raised
automatically when the owner approves, so the DPO is never asked to review
an idea the owner has already rejected. Not permitted can only be rejected
(returned for redesign); decide refuses "approve".

Reproducibility (decision T09-D2). The exact confirmed answers are stored in
intake_answers.csv with the rules version and triage date. Before any
approval is applied, the rules are re-run on those answers: if the tier or
rules fired no longer match the register, or the rules version has changed,
the approval is refused and the idea must be re-triaged.

Conditions (decision T09-D3) are written to conditions.csv when the use case
becomes Approved, with due dates counted from the approval date. Until then
they are shown on the approval card, so the approver sees them first.

Standard-library Python only.
"""

import hashlib
import re
from datetime import date, datetime, timezone
from pathlib import Path

from core import decision_log, guards, intake
from core.decision_log import LogError
from core.schema import UTC_FORMAT, column_names
from core.intake import same_person
from core.store import StoreError, check_writable, next_id, read_rows, safe, write_rows
from core.triage import TriageError, _add_months, apply_rules, load_rules

PROJECT_DIR = Path(__file__).resolve().parent.parent
AGENT = "Intake and Triage"
LIVE = ("Proposed", "Approved", "Paused")
DECIDER = decision_log.DECISION_WRITER          # "tower decide"
MIN_REASON_WORDS = 4
ANSWER_FIELDS = [c for c in column_names("intake_answers.csv")
                 if c not in ("use_case_id", "idea_id", "triage_date", "confirmed_at",
                              "proposer_name", "rules_version", "guard_flags")]


class ApprovalError(Exception):
    """Raised when a triage or decision is refused. Nothing has been written."""


def _now():
    return datetime.now(timezone.utc).strftime(UTC_FORMAT)


def _paths(project_dir):
    d = Path(project_dir) / "data"
    paths = {n: d / f"{n}.csv" for n in ("use_case_backlog", "use_case_register",
                                          "intake_answers", "approvals", "conditions")}
    paths["log"] = d / "decision_log.csv"
    return paths


def _approvers(project_dir):
    approvers = decision_log.load_config(project_dir).get("approvers", {})
    if not isinstance(approvers, dict) or not approvers:
        raise ApprovalError("config.json has no approvers.")
    return approvers


def _check_log(paths):
    ok, message = decision_log.verify_chain(decision_log.ensure_log(paths["log"]))
    if not ok:
        raise ApprovalError("The Decision Log fails verification, so nothing was written. " + message)


def _a1_role(function, proposer_name, approvers):
    """The owner approves A1, unless the owner proposed the idea; then the
    programme lead approves instead (design spec Section 6)."""
    role = f"{function} lead"
    if same_person(approvers.get(role), proposer_name):
        return "Programme lead"
    return role


def answers_fingerprint(row):
    """SHA-256 of a stored answers row. Written into the triage log row, which
    is itself hash-chained, so a later hand edit to the stored answers (or to
    the register to match them) is caught before any approval."""
    columns = column_names("intake_answers.csv")
    return hashlib.sha256("\x1f".join(row.get(c, "") for c in columns).encode("utf-8")).hexdigest()


def triage_log_row(log_rows, uc_id):
    """The tier and answers fingerprint recorded in the original triage log row."""
    for r in log_rows:
        if r["entry_type"] == "Recommendation" and r["agent"] == AGENT and r["item_ref"] == uc_id:
            # Both come first in the evidence, before any free text.
            tier = re.match(r"tier: ([A-Za-z ]+?); ", r["evidence"])
            fp = re.match(r"tier: [A-Za-z ]+?; answers fingerprint: ([0-9a-f]{64});", r["evidence"])
            if tier and fp:
                return tier.group(1), fp.group(1)
    return None, None


def _answers_to_idea(row):
    idea = {f: row[f] for f in ANSWER_FIELDS}
    idea["data_types"] = [v.strip() for v in row["data_types"].split(";") if v.strip()]
    return idea


# ---------------------------------------------------------------------------
# 1. Commit a confirmed triage
# ---------------------------------------------------------------------------

def commit_triage(draft_path, *, confirmed, request, project_dir=PROJECT_DIR,
                  today=None, now=None):
    """Triage a confirmed draft and write every record. Returns a dict with
    the use case ID, approval ID, triage result and any guard flags."""
    drafts = intake.drafts_dir(project_dir).resolve()
    if Path(draft_path).resolve().parent != drafts:
        raise ApprovalError("Triage only runs on a draft in intake/drafts (started with "
                            "'intake start'). Submitted drafts cannot be triaged again.")
    if not confirmed:
        raise ApprovalError("Triage needs --confirmed: the proposer must first confirm "
                            "the 'check your answers' summary.")
    project_dir = Path(project_dir)
    paths = _paths(project_dir)
    rules = load_rules(project_dir / "rules" / "rules.json")
    draft = intake.load_draft(draft_path)
    answers = draft["answers"]
    issues = intake.problems(rules, answers)
    if issues:
        raise ApprovalError("Not ready for triage: " + "; ".join(issues))
    if draft.get("summary_shown_for") != intake.answers_fingerprint(answers):
        raise ApprovalError("Show the proposer the 'check your answers' summary (intake summary) "
                            "for these exact answers, and get their confirmation, before triage.")
    today = today or datetime.now(timezone.utc).date()
    if isinstance(today, str):
        today = date.fromisoformat(today)
    now = now or _now()
    approvers = _approvers(project_dir)
    _check_log(paths)
    check_writable([paths[n] for n in ("use_case_backlog", "use_case_register", "intake_answers",
                                       "approvals", "log")])

    backlog = read_rows(paths["use_case_backlog"])
    register = read_rows(paths["use_case_register"])
    stored = read_rows(paths["intake_answers"])
    approvals = read_rows(paths["approvals"])

    idea_id = draft.get("idea_id") or ""
    if idea_id:
        if not any(r["idea_id"] == idea_id for r in backlog):
            raise ApprovalError(f"{idea_id} is not in the backlog.")
        live = [r for r in register if r["idea_id"] == idea_id and r["status"] in LIVE]
        if live:
            raise ApprovalError(f"{idea_id} already has {live[0]['use_case_id']} with status "
                                f"{live[0]['status']}. It can be triaged again only after that "
                                "entry is rejected or retired.")
    # The same idea submitted again as a "new" idea is caught by its title and function.
    twin = [r for r in register if r["status"] in LIVE and r["function"] == answers["function"]
            and intake.title_key(r["title"]) == intake.title_key(answers["title"])
            and r["idea_id"] != idea_id]
    if twin:
        raise ApprovalError(f"{twin[0]['use_case_id']} ({twin[0]['idea_id']}) already has this title "
                            f"in {answers['function']}, with status {twin[0]['status']}. Use "
                            f"'intake start {twin[0]['idea_id']}' once it is rejected, or give the "
                            "idea a title that says how it differs.")

    # The tier is set here, by the rules, and nowhere else.
    idea = {k: v for k, v in answers.items() if k in rules["inputs"]}
    idea["idea_id"] = idea_id
    try:
        result = apply_rules(idea, rules, today)
    except TriageError as e:
        raise ApprovalError(str(e))
    flags = guards.flag_instruction_text(answers.get("title"), answers.get("description"))

    new_backlog_row = None
    if not idea_id:
        idea_id = next_id(backlog, "idea_id", "IDEA-", 4)
        new_backlog_row = {
            "idea_id": idea_id, "submitted_date": today.isoformat(),
            "function": answers["function"], "proposer_name": safe(answers["proposer_name"]),
            "proposer_role": answers["proposer_role"], "title": safe(answers["title"]),
            "description": safe(answers["description"]),
            "data_types": "; ".join(answers["data_types"]),
            "client_data": answers["client_data"], "personal_data": answers["personal_data"],
            "special_category": answers["special_category"],
            "automated_decision": answers["automated_decision"],
            "external_publication": answers["external_publication"],
            "vendor": safe(answers["vendor"]), "human_review": answers["human_review"],
        }
    proposer = safe(answers["proposer_name"])

    uc_id = next_id(register, "use_case_id", "UC-", 3)
    entry = dict(result["register_entry"], use_case_id=uc_id, idea_id=idea_id,
                 title=safe(answers["title"]))
    answer_row = {"use_case_id": uc_id, "idea_id": idea_id, "triage_date": today.isoformat(),
                  "confirmed_at": now, "proposer_name": proposer,
                  "rules_version": rules["version"], "guard_flags": "; ".join(flags)}
    for f in ANSWER_FIELDS:
        value = answers[f]
        answer_row[f] = "; ".join(value) if isinstance(value, list) else safe(value)

    role = _a1_role(answers["function"], proposer, approvers)
    apr_id = next_id(approvals, "approval_id", "APR-", 4)
    apr_row = {"approval_id": apr_id, "created": now, "approval_type": "A1", "item_ref": uc_id,
               "item_file": "use_case_register.csv", "requested_by": AGENT,
               "approver_role": role, "approver_name": approvers[role], "status": "Pending",
               "item_status": "", "decided_at": "", "reason": ""}

    if new_backlog_row:
        write_rows(paths["use_case_backlog"], backlog + [new_backlog_row])
    write_rows(paths["use_case_register"], register + [entry])
    write_rows(paths["intake_answers"], stored + [answer_row])
    write_rows(paths["approvals"], approvals + [apr_row])

    next_step = {"Green": f"{apr_id} (A1) to {approvers[role]}, {role}",
                 "Amber": f"{apr_id} (A1) to {approvers[role]}, {role}",
                 "Red": f"{apr_id} (A1) to {approvers[role]}, {role}; then A2 to the Data Protection Officer",
                 "Not permitted": f"{apr_id} (A1) to {approvers[role]}, {role}, to record the return for redesign"}
    decision_log.append_entry(
        request=request, agent=AGENT, entry_type="Recommendation", human_decision="Pending",
        item_ref=uc_id,
        recommendation=f"{uc_id} '{entry['title']}' triaged {result['tier']} by the rules; "
                       f"route: {result['route']}. Approval requested: {next_step[result['tier']]}.",
        evidence=f"tier: {result['tier']}; answers fingerprint: {answers_fingerprint(answer_row)}; "
                 f"rules fired: {entry['rules_fired']}; guard flags: {', '.join(flags) or 'none'}; "
                 f"answers confirmed by {proposer} at {now}",
        path=paths["log"], timestamp=now, project_dir=project_dir)
    # Keep the confirmed draft as a record, out of the drafts folder.
    done = Path(project_dir) / "intake" / "submitted"
    done.mkdir(parents=True, exist_ok=True)
    try:
        Path(draft_path).replace(done / f"{uc_id}-{Path(draft_path).name}")
    except OSError:
        pass                                        # the stored answers are the record
    return {"use_case_id": uc_id, "idea_id": idea_id, "approval_id": apr_id, "result": result,
            "flags": flags, "approver_role": role, "approver_name": approvers[role]}


# ---------------------------------------------------------------------------
# 2. What needs a decision, and the evidence-first card
# ---------------------------------------------------------------------------

def pending(project_dir=PROJECT_DIR):
    rows = read_rows(_paths(project_dir)["approvals"])
    return sorted((r for r in rows if r["status"] == "Pending"), key=lambda r: r["created"])


def register_tiers(project_dir=PROJECT_DIR):
    return {r["use_case_id"]: r["tier"] for r in read_rows(_paths(project_dir)["use_case_register"])}


def card(approval_id, project_dir=PROJECT_DIR):
    """Plain-text approval card. Evidence first, recommendation last."""
    paths = _paths(project_dir)
    apr = _find(read_rows(paths["approvals"]), "approval_id", approval_id)
    if apr["approval_type"] in ("A3", "A4"):            # T11 intervention plans
        from core import change
        return change.plan_card(apr, project_dir)
    if apr["approval_type"] == "A5":                    # T13 steering pack
        from core import pack
        return pack.pack_card(apr, project_dir)
    if apr["item_file"] != "use_case_register.csv":
        return f"{approval_id} is a {apr['approval_type']} approval for {apr['item_ref']}."
    reg = _find(read_rows(paths["use_case_register"]), "use_case_id", apr["item_ref"])
    stored = _find(read_rows(paths["intake_answers"]), "use_case_id", apr["item_ref"])
    rules = load_rules(Path(project_dir) / "rules" / "rules.json")
    result = apply_rules(_answers_to_idea(stored), rules, stored["triage_date"])
    backlog = _find(read_rows(paths["use_case_backlog"]), "idea_id", reg["idea_id"])

    out = [f"APPROVAL {approval_id} - {apr['approval_type']} - status {apr['status']}",
           f"Decides: {apr['approver_name']} ({apr['approver_role']})", "",
           f"1. THE IDEA  {reg['use_case_id']} ({reg['idea_id']}): {reg['title']}",
           f"   {backlog['description']}",
           f"   Proposed by {stored['proposer_name']}, {reg['function']}. "
           f"Answers confirmed {stored['confirmed_at']}.", "",
           "2. THE CONFIRMED ANSWERS THE RULES USED"]
    for q in intake.question_list(rules):
        if q["field"] in ANSWER_FIELDS:
            value = stored[q["field"]]
            shown = value if q["field"] in ("data_types", "vendor", "function") else intake.label(q["field"], value)
            out.append(f"   - {q['question']} {shown}")
    out += ["", f"3. RULES THAT FIRED (rules version {stored['rules_version']})"]
    out += [f"   - {r['rule']} (sets at least {_tier_name(rules, r['tier'])}): {r['reason']}"
            for r in result["reasons"]]
    if result["conditions"]:
        out += ["", "4. CONDITIONS THAT WILL APPLY IF APPROVED (due dates counted from approval)"]
        out += [f"   - {c['id']} [{c['owner_role']}]: {c['text']}" for c in result["conditions"]]
    flags = stored["guard_flags"]
    out += ["", "5. CHECKS FOR THE APPROVER",
            f"   - Instruction-like text in the title or description: {flags or 'none found'}"
            + (" (monitoring only; it did not change the tier)" if flags else ""),
            f"   - Earlier triage of this idea: {_history(paths, reg) or 'none'}", "",
            f"6. RECOMMENDATION FROM THE RULES: {reg['tier']} - {reg['route']}",
            f"   {result['tier_meaning']}"]
    if reg["tier"] == "Not permitted":
        out.append("   This can only be rejected (returned to the proposer for redesign).")
    elif reg["tier"] == "Red" and apr["approval_type"] == "A1":
        out.append("   If this A1 is approved, A2 goes to the Data Protection Officer before it can be used.")
    out += ["", "To decide (the approver runs this; give your reason in your own words):",
            f'   python tower.py decide {approval_id} --decision approve|reject '
            f'--approver "{apr["approver_name"]}" --reason "..."']
    return "\n".join(out)


def _tier_name(rules, level):
    return next(t["name"] for t in rules["tiers"] if t["level"] == level)


def _history(paths, reg):
    """Earlier entries for the same idea, or with the same title in the same function."""
    earlier = [r for r in read_rows(paths["use_case_register"])
               if r["use_case_id"] != reg["use_case_id"]
               and (r["idea_id"] == reg["idea_id"]
                    or (r["function"] == reg["function"]
                        and intake.title_key(r["title"]) == intake.title_key(reg["title"])))]
    return "; ".join(f"{r['use_case_id']} {r['tier']} ({r['status']})" for r in earlier)


def _find(rows, column, value):
    row = next((r for r in rows if r[column] == value), None)
    if row is None:
        raise ApprovalError(f"{value} was not found.")
    return row


# ---------------------------------------------------------------------------
# 3. Recording a person's decision
# ---------------------------------------------------------------------------

def decide(approval_id, decision, approver, reason, *, project_dir=PROJECT_DIR, now=None,
           checked=None):
    """Record a human decision on an A1, A2, A3 or A4 approval (A3 and A4,
    intervention plans, are handled by core/change.py from T11). Returns a short
    description of what changed. Raises ApprovalError (nothing written) if
    any check fails."""
    project_dir = Path(project_dir)
    paths = _paths(project_dir)
    now = now or _now()
    decision = (decision or "").strip().lower()
    approver = " ".join((approver or "").split())
    reason = " ".join((reason or "").split())
    if decision not in ("approve", "reject"):
        raise ApprovalError("--decision must be approve or reject.")
    if len({w.casefold() for w in re.findall(r"[^\W\d_]{3,}", reason)}) < MIN_REASON_WORDS:
        raise ApprovalError(f"Give a reason of at least {MIN_REASON_WORDS} different words "
                            "(three letters or more), in your own words.")
    approvers = _approvers(project_dir)
    _check_log(paths)
    check_writable([paths[n] for n in ("approvals", "use_case_register", "conditions", "log")])

    approvals = read_rows(paths["approvals"])
    apr = _find(approvals, "approval_id", approval_id)
    if apr["approval_type"] not in ("A1", "A2", "A3", "A4", "A5"):
        raise ApprovalError(f"{approval_id} is {apr['approval_type']}; this command handles "
                            "A1 to A5 so far. Other approval types are added in later tasks.")
    if apr["status"] != "Pending":
        raise ApprovalError(f"{approval_id} is already {apr['status']}.")
    if approver != apr["approver_name"] or approvers.get(apr["approver_role"]) != approver:
        raise ApprovalError(f"{approval_id} must be decided by {apr['approver_name']} "
                            f"({apr['approver_role']}), as named in config.json.")
    if apr["approval_type"] == "A5":                 # T13 steering pack
        from core import pack
        try:
            return pack.decide_pack(apr, approvals, decision, approver, reason, checked, paths,
                                    project_dir, now, approvers)
        except pack.PackError as e:
            raise ApprovalError(str(e))
    if apr["approval_type"] in ("A3", "A4"):         # T11 intervention plans
        from core import change
        try:
            return change.decide_plan(apr, approvals, decision, approver, reason, paths,
                                      project_dir, now, approvers)
        except change.ChangeError as e:
            raise ApprovalError(str(e))

    register = read_rows(paths["use_case_register"])
    reg = _find(register, "use_case_id", apr["item_ref"])
    stored = _find(read_rows(paths["intake_answers"]), "use_case_id", reg["use_case_id"])
    if same_person(approver, stored["proposer_name"]):
        raise ApprovalError("The person who proposed the idea cannot approve it.")
    if reg["status"] != "Proposed":
        raise ApprovalError(f"{reg['use_case_id']} is {reg['status']}, not Proposed.")
    if apr["approval_type"] == "A2":
        a1 = [r for r in approvals if r["item_ref"] == reg["use_case_id"] and r["approval_type"] == "A1"]
        if not any(r["status"] == "Approved" for r in a1):
            raise ApprovalError("A2 needs an approved A1 first.")

    rules = load_rules(project_dir / "rules" / "rules.json")
    if decision == "approve":
        if reg["tier"] == "Not permitted":
            raise ApprovalError("A Not permitted idea cannot be approved. Reject it to return "
                                "it to the proposer for redesign.")
        if (reg["tier"] == "Red" and apr["approval_type"] == "A1"
                and same_person(approvers.get("Data Protection Officer"), stored["proposer_name"])):
            raise ApprovalError("The Data Protection Officer proposed this Red-tier idea, so A2 "
                                "could not be independent. Reject it and escalate to the "
                                "programme sponsor outside the system.")
        if stored["rules_version"] != rules["version"]:
            raise ApprovalError(f"The rules changed (version {stored['rules_version']} at triage, "
                                f"{rules['version']} now). Reject this and triage the idea again.")
        logged_tier, logged_fp = triage_log_row(decision_log.read_log(paths["log"]), reg["use_case_id"])
        if logged_tier != reg["tier"] or logged_fp != answers_fingerprint(stored):
            raise ApprovalError(f"{reg['use_case_id']}: the register or stored answers differ from "
                                "what the Decision Log recorded at triage. Nothing approved; ask "
                                "the programme lead to investigate.")
        check = apply_rules(_answers_to_idea(stored), rules, stored["triage_date"])
        if check["tier"] != reg["tier"] or check["register_entry"]["rules_fired"] != reg["rules_fired"]:
            raise ApprovalError(f"{reg['use_case_id']}: the register no longer matches the stored "
                                "answers. Nothing approved; ask the programme lead to investigate.")

    today = now[:10]
    changes, new_a2 = [], None
    apr.update(status="Approved" if decision == "approve" else "Rejected", decided_at=now,
               reason=safe(reason))
    conditions = read_rows(paths["conditions"])
    new_conditions = []

    if decision == "reject":
        reg["status"] = "Rejected"
        changes.append(f"{reg['use_case_id']} set to Rejected"
                       + (" (returned to the proposer for redesign)" if reg["tier"] == "Not permitted" else ""))
    elif reg["tier"] == "Red" and apr["approval_type"] == "A1":
        role = "Data Protection Officer"
        new_a2 = {"approval_id": next_id(approvals, "approval_id", "APR-", 4), "created": now,
                  "approval_type": "A2", "item_ref": reg["use_case_id"],
                  "item_file": "use_case_register.csv", "requested_by": AGENT,
                  "approver_role": role, "approver_name": approvers[role], "status": "Pending",
                  "item_status": "", "decided_at": "", "reason": ""}
        approvals.append(new_a2)
        changes.append(f"{reg['use_case_id']} stays Proposed; {new_a2['approval_id']} (A2) raised "
                       f"for {approvers[role]}, Data Protection Officer")
    else:
        # Green or Amber after A1, or Red after A2: the use case is approved.
        result = apply_rules(_answers_to_idea(stored), rules, today)
        names = [r["approver_name"] for r in approvals
                 if r["item_ref"] == reg["use_case_id"] and r["status"] == "Approved"]
        reg.update(status="Approved", approved_by="; ".join(names), approved_date=today,
                   review_date=result["register_entry"]["review_date"])
        for c in result["conditions"]:
            cid = next_id(conditions + new_conditions, "condition_id", "C-", 3)
            new_conditions.append({"condition_id": cid, "use_case_id": reg["use_case_id"],
                                   "condition": f"{c['id']}: {c['text']}", "owner_role": c["owner_role"],
                                   "due_date": c["due_date"], "status": "Open",
                                   "closed_by": "", "closed_date": ""})
        changes.append(f"{reg['use_case_id']} set to Approved by {reg['approved_by']}; review "
                       f"{reg['review_date']}; {len(new_conditions)} condition(s) opened")

    # Check the log row before writing anything, so a refused row writes nothing.
    log_row = dict(request=f"Decision on {approval_id} ({apr['approval_type']}) for {reg['use_case_id']}",
                   agent=DECIDER, entry_type="Decision",
                   human_decision="Approved" if decision == "approve" else "Rejected",
                   item_ref=approval_id,
                   recommendation=f"Rules tier {reg['tier']}; route {reg['route']}",
                   evidence="; ".join(changes), approver=approver, reason=reason)
    probe = {c: "" for c in decision_log.COLUMNS}
    probe.update({k: safe(v) for k, v in log_row.items()})
    earlier = {r["log_id"] for r in decision_log.read_log(paths["log"])}
    issues = decision_log.check_entry(probe, earlier, set(approvers.values()))
    if issues:
        raise ApprovalError("Decision refused: " + "; ".join(issues))

    write_rows(paths["approvals"], approvals)
    write_rows(paths["use_case_register"], register)
    if new_conditions:
        write_rows(paths["conditions"], conditions + new_conditions)
    decision_log.append_entry(**log_row, path=paths["log"], timestamp=now, project_dir=project_dir)
    if new_a2:
        decision_log.append_entry(
            request=f"A1 approved for Red-tier {reg['use_case_id']}", agent=DECIDER,
            entry_type="Recommendation", human_decision="Pending", item_ref=reg["use_case_id"],
            recommendation=f"{new_a2['approval_id']} (A2) raised for the Data Protection Officer",
            evidence=f"tier Red requires A1 and A2; A1 {approval_id} approved by {approver}",
            path=paths["log"], timestamp=now, project_dir=project_dir)
    return changes


__all__ = ["ApprovalError", "commit_triage", "pending", "card", "decide", "StoreError", "LogError"]
