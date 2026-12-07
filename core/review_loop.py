"""
Review loop for Control Tower version 2 (T35): draft, code check, independent
Reviewer, at most one revision (design spec 5.5, D21, key decision 29).

Order: the drafter writes; the deterministic check always runs first; a draft
that fails it goes back to the drafter (if budget remains) and never reaches the
Reviewer; the Reviewer sees only the evidence pack, the draft and the check
result (round 2 adds the round-1 findings, never the verdict word). The drafter
is called at most 1 + MAX_REVISIONS times in total, whichever check sent the
draft back, so the Reviewer is called at most twice.

The Reviewer call is injectable (review_fn) for tests; the default is
core.reviewer.review, imported when first needed.

Standard-library Python only.
"""

import csv
import hashlib
from datetime import datetime, timezone
from pathlib import Path

MAX_REVISIONS = 1
LOG_HEADER = ["timestamp", "kind", "round", "verdict", "n_findings", "run_id", "trace",
              "draft_sha256"]


def _log_verdict(log_path, kind, rnd, result, draft):
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    new = not log_path.exists() or log_path.stat().st_size == 0
    with log_path.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(LOG_HEADER)
        w.writerow([datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), kind, rnd,
                    result.get("verdict", ""), len(result.get("findings") or []),
                    result.get("run_id", ""), result.get("trace", ""),
                    hashlib.sha256(draft.encode("utf-8")).hexdigest()])


def run_loop(pack, draft_fn, *, kind, check_fn, client, runs_dir, model, log_path, names=(),
             review_fn=None):
    if review_fn is None:
        from core import reviewer                      # imported late: tests inject a fake
        review_fn = reviewer.review
    max_drafts = 1 + MAX_REVISIONS
    drafts = rounds = 0
    verdicts, findings, problems = [], [], []
    prior, feedback, draft = None, None, ""
    reviewed = None                                   # last draft the Reviewer failed (QA finding 3)

    def result(status):
        return {"status": status, "draft": draft, "rounds": rounds, "drafts": drafts,
                "verdicts": verdicts, "findings": findings, "check_problems": problems}

    while True:
        draft = draft_fn(feedback)
        drafts += 1
        checked = check_fn(draft)
        # A string (for example PACK_CHECK_NONE) means no code check exists: no problems,
        # and the text goes to the Reviewer as the check result.
        problems = [] if isinstance(checked, str) else list(checked or [])
        check_result = checked if isinstance(checked, str) else problems
        if problems:
            if drafts < max_drafts:
                feedback = {"check_problems": problems}
                continue
            if reviewed is not None:
                # The Reviewer failed the earlier draft and the revision failed the code
                # check: the reviewed draft still goes to the programme lead as "review
                # failed" (spec 5.5 step 5), never dropped. check_problems says why.
                draft = reviewed
                return result("review_failed")
            return result("check_failed")
        rounds += 1
        res = review_fn(pack, draft, check_result, kind=kind, client=client, runs_dir=runs_dir,
                        model=model, prior_findings=prior, names=names)
        verdict = res.get("verdict", "invalid")
        if verdict not in ("pass", "fail"):
            verdict = "invalid"
        # T14 fix: a pass may now carry major unsupported-claim or omission findings as comments
        # for the approver (severity threshold in core/reviewer.py), so it is no longer invalid.
        res = dict(res, verdict=verdict)
        _log_verdict(log_path, kind, rounds, res, draft)
        verdicts.append(verdict)
        # An invalid later round keeps the earlier round's findings (QA finding 4).
        findings = list(res.get("findings") or []) or (findings if verdict == "invalid" else [])
        if verdict == "pass":
            return result("passed")
        if drafts >= max_drafts:
            return result("review_failed")
        reviewed = draft
        prior = findings or None                      # findings only, never the verdict word
        feedback = {"findings": findings}


def review_card(result):
    status = result.get("status")
    if status == "review_failed":
        lines = ["REVIEW FAILED", ""]
        if not result.get("findings"):
            lines.append("The Reviewer's answer could not be used, so the draft is not cleared.")
        for f in result.get("findings") or []:
            lines.append(f"- [{f.get('severity', '')}] {f.get('type', '')}: "
                         f"{f.get('sentence') or '(no single sentence)'}")
            lines.append(f"  Evidence: {f.get('evidence', '')}")
        lines += ["", "The programme lead decides at A3. Nothing has been approved or sent."]
        return "\n".join(lines)
    if status == "check_failed":
        lines = ["CHECK FAILED - not submitted for approval", ""]
        lines += [f"- {p}" for p in result.get("check_problems") or []]
        return "\n".join(lines)
    return ""
