"""
Run the Change and Enablement drafter and the Reviewer, then hand the plan to the
programme lead (T35). Before this module nothing called submit_plan after the review
loop, so a "review failed" result never reached a person.

  passed, or review_failed  the plan is submitted with change.submit_plan (version 1,
                            unchanged: it re-runs plan_check and raises A3). The result is
                            saved as outputs/reviews/<PLAN-nnnn>.json. A failed review is
                            shown above the plan on the approval card, never hidden.
  check_failed              nothing is submitted (no A3). The result is saved as
                            outputs/reviews/unsubmitted-<UTC timestamp>.json.
  no_plan                   no plan is indicated or the data cannot support one: no model call.

The Reviewer never approves anything. The programme lead decides at A3.

Standard-library Python only.
"""

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from core import approvals, change, change_v2, plan_check, review_loop, reviewer, runtime, trace
from core.store import read_rows

PROJECT_DIR = runtime.PROJECT_DIR
REVIEW_DIR = Path("outputs") / "reviews"
VERDICT_LOG = REVIEW_DIR / "verdicts.csv"


def _save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _unsubmitted_path(folder):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path, n = folder / f"unsubmitted-{stamp}.json", 1
    while path.exists():                                   # never overwrite an earlier record
        n += 1
        path = folder / f"unsubmitted-{stamp}-{n}.json"
    return path


def run_and_submit(function, *, client, project_dir=PROJECT_DIR, role_levels=None, notes="",
                   runs_dir=None, names=None):
    project_dir = Path(project_dir)
    runs_dir = runs_dir or project_dir / "runs"
    try:
        pack = change.build_pack(function, role_levels, notes, project_dir)
    except change.ChangeError as e:
        return {"status": "no_plan", "plan_id": None, "approval_id": None, "reason": str(e)}
    if not pack["plan_indicated"]:
        return {"status": "no_plan", "plan_id": None, "approval_id": None,
                "reason": pack["no_plan_reason"]}

    config = runtime.load_config_v2(project_dir)
    if names is None:
        names = runtime.blocked_names(project_dir)
    drafter = change_v2.make_draft_fn(function, client=client, project_dir=project_dir,
                                      role_levels=role_levels, notes=notes, runs_dir=runs_dir)
    draft_traces, review_runs = [], []

    def draft_fn(feedback):
        text = drafter(feedback)
        run = (drafter.last or {}).get("run")
        if run is not None:
            draft_traces.append({"run_id": run.run_id, "trace": trace.log_reference(run.run_dir)})
        return text

    def review_fn(review_pack, *args, **kw):
        # Spec 5.5: the Reviewer gets "the evidence pack and fact ledger". The drafter's
        # theme counts and past reasons are code-built evidence too, so the Reviewer gets
        # the same tool results (from the tool state, never from the drafting messages).
        # Without them every tool-sourced claim looked unsupported (T11 re-run, attempt 3).
        state = (drafter.last or {}).get("state") or {}
        evidence = dict(review_pack, theme_counts=state.get("themes"),
                        past_decision_reasons=state.get("reasons"))
        res = reviewer.review(evidence, *args, **kw)
        review_runs.append({"run_id": res["run_id"], "trace": res["trace"],
                            "verdict": res["verdict"], "error": res.get("error", "")})
        return res

    def check_fn(text):
        last = drafter.last or {}
        if last.get("status") == "tools_not_called":           # say why, not "missing header"
            return list(last["problems"])
        return plan_check.check(text, pack)

    result = review_loop.run_loop(
        pack, draft_fn, kind="plan", check_fn=check_fn,
        client=client, runs_dir=runs_dir, model=config["model"],
        log_path=project_dir / VERDICT_LOG, names=names, review_fn=review_fn)
    record = {"function": function, "pack_id": pack["pack_id"], "status": result["status"],
              "findings": result["findings"], "check_problems": result["check_problems"],
              "rounds": result["rounds"], "drafts": result["drafts"], "verdicts": result["verdicts"],
              "reviewer_runs": review_runs, "drafter_runs": draft_traces}
    folder = project_dir / REVIEW_DIR

    if result["status"] == "check_failed":
        record["draft"] = result["draft"]
        _save(_unsubmitted_path(folder), record)
        return {"status": "check_failed", "plan_id": None, "approval_id": None}

    change.save_pack(pack, project_dir)                    # submit_plan loads the pack by its ID
    with tempfile.TemporaryDirectory(prefix="ct_submit_") as tmp:
        path = Path(tmp) / "plan.md"
        path.write_text(result["draft"], encoding="utf-8")
        try:
            sub = change.submit_plan(path, project_dir=project_dir)
        except change.ChangeError as e:                    # for example a plan already waiting at A3
            record.update(submit_error=str(e), draft=result["draft"])
            _save(_unsubmitted_path(folder), record)
            return {"status": "submit_failed", "plan_id": None, "approval_id": None,
                    "error": str(e), "review_status": result["status"]}
    record.update(plan_id=sub["plan_id"], approval_id=sub["approval_id"])
    _save(folder / f"{sub['plan_id']}.json", record)
    return {"status": result["status"], "plan_id": sub["plan_id"], "approval_id": sub["approval_id"]}


def review_card_for(approval_id, project_dir=PROJECT_DIR):
    """The approval card. When the stored review failed, its findings sit directly above
    the plan card. A pass adds nothing: the text is exactly change.plan_card's output."""
    project_dir = Path(project_dir)
    card = approvals.card(approval_id, project_dir)
    apr = next((r for r in read_rows(project_dir / "data" / "approvals.csv")
                if r["approval_id"] == approval_id), None)
    stored = project_dir / REVIEW_DIR / f"{apr['item_ref']}.json" if apr else None
    if stored is None or not stored.exists():
        return card
    try:
        result = json.loads(stored.read_text(encoding="utf-8"))
    except ValueError:
        return card
    above = review_loop.review_card(result) if result.get("status") == "review_failed" else ""
    return f"{above}\n\n{card}" if above else card
