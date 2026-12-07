"""
Tests for the review loop (T35): loop limits, verdict log, review card and the
independence of the Reviewer from the drafter's context.

Run:  python -m unittest tests.test_review_loop -v
"""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from core import review_loop, trace as trace_mod
from tests.test_runtime import ScriptedClient, text_reply

try:
    from core import reviewer
except ImportError:                                  # builder B's module not written yet
    reviewer = None

FINDING = {"severity": "major", "type": "tone", "sentence": "Staff must comply.",
           "evidence": "Pack: tone rule."}


class Fakes:
    """Records the order of every call so tests can check it."""

    def __init__(self, check_script=None, verdicts=None):
        self.order, self.reviews, self.feedbacks = [], [], []
        self.check_script = list(check_script or [])
        self.verdicts = list(verdicts or ["fail", "fail"])
        self.n = 0

    def draft_fn(self, feedback):
        self.order.append("draft")
        self.feedbacks.append(feedback)
        self.n += 1
        return f"Draft number {self.n}."

    def check_fn(self, text):
        self.order.append("check")
        return self.check_script.pop(0) if self.check_script else []

    def review_fn(self, pack, draft, check_result, *, kind, client, runs_dir, model,
                  prior_findings=None, names=()):
        self.order.append("review")
        self.reviews.append({"draft": draft, "prior": prior_findings})
        v = self.verdicts.pop(0)
        return {"verdict": v, "findings": [FINDING] if v != "pass" else [],
                "run_id": f"RUN-fake{len(self.reviews)}", "trace": f"run:RUN-fake{len(self.reviews)}",
                "error": ""}


class LoopTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ct_loop_"))
        self.log = self.tmp / "logs" / "review.csv"

    def go(self, f):
        return review_loop.run_loop({"x": 1}, f.draft_fn, kind="plan", check_fn=f.check_fn,
                                    client=None, runs_dir=self.tmp, model="m", log_path=self.log,
                                    review_fn=f.review_fn)

    def test_review_fail_then_check_fail_still_reaches_the_lead(self):
        # QA finding 3: the reviewed draft goes on as "review failed", never dropped.
        f = Fakes(check_script=[[], ["bad"]], verdicts=["fail"])
        r = self.go(f)
        self.assertEqual((r["status"], r["rounds"], r["drafts"]), ("review_failed", 1, 2))
        self.assertEqual(r["draft"], "Draft number 1.")
        self.assertEqual(r["findings"], [FINDING])
        self.assertEqual(r["check_problems"], ["bad"])

    def test_pass_may_carry_an_advisory_unsupported_claim(self):
        # T14 fix: code sets the verdict, and a major unsupported claim is a comment, not a block.
        f = Fakes(verdicts=["pass", "pass"])
        base = f.review_fn
        f.review_fn = lambda *a, **k: dict(base(*a, **k), unsupported_claims=["a claim"])
        self.assertEqual(self.go(f)["verdicts"], ["pass"])

    def test_invalid_second_round_keeps_first_round_findings(self):
        # QA finding 4.
        f = Fakes(verdicts=["fail", "invalid"])
        base = f.review_fn
        f.review_fn = lambda *a, **k: (lambda res: dict(res, findings=[]) if res["verdict"] == "invalid"
                                       else res)(base(*a, **k))
        r = self.go(f)
        self.assertEqual((r["status"], r["findings"]), ("review_failed", [FINDING]))

    def test_always_failing_reviewer_stops_at_two_rounds(self):
        f = Fakes(verdicts=["fail", "fail", "fail"])
        r = self.go(f)
        self.assertEqual(r["status"], "review_failed")
        self.assertEqual((r["rounds"], r["drafts"]), (2, 2))
        self.assertEqual(len(f.reviews), 2)
        self.assertTrue(review_loop.review_card(r).startswith("REVIEW FAILED"))
        self.assertIn("A3", review_loop.review_card(r))

    def test_drafter_always_failing_check_never_reaches_reviewer(self):
        f = Fakes(check_script=[["bad one"], ["bad two"], ["bad three"]])
        r = self.go(f)
        self.assertEqual(r["status"], "check_failed")
        self.assertEqual((r["drafts"], r["rounds"], len(f.reviews)), (2, 0, 0))
        self.assertTrue(review_loop.review_card(r).startswith(
            "CHECK FAILED - not submitted for approval"))
        self.assertFalse(self.log.exists())

    def test_fail_then_pass(self):
        f = Fakes(verdicts=["fail", "pass"])
        r = self.go(f)
        self.assertEqual((r["status"], r["rounds"], r["drafts"]), ("passed", 2, 2))
        self.assertEqual(f.feedbacks, [None, {"findings": [FINDING]}])
        self.assertEqual(f.reviews[1]["prior"], [FINDING])
        self.assertIsNone(f.reviews[0]["prior"])

    def test_pass_first_adds_nothing(self):
        f = Fakes(verdicts=["pass"])
        r = self.go(f)
        self.assertEqual((r["status"], r["rounds"], r["drafts"]), ("passed", 1, 1))
        self.assertEqual(review_loop.review_card(r), "")

    def test_invalid_verdict_counts_as_fail(self):
        f = Fakes(verdicts=["invalid", "pass"])
        r = self.go(f)
        self.assertEqual((r["status"], r["rounds"], r["drafts"]), ("passed", 2, 2))
        self.assertEqual(r["verdicts"], ["invalid", "pass"])
        f2 = Fakes(verdicts=["invalid", "invalid"])
        r2 = self.go(f2)
        self.assertEqual((r2["status"], r2["rounds"]), ("review_failed", 2))

    def test_check_before_every_review_and_shared_draft_budget(self):
        f = Fakes(check_script=[["bad"], []], verdicts=["fail"])
        r = self.go(f)       # draft 1 fails check, draft 2 passes check, review fails, no budget left
        self.assertEqual(f.order, ["draft", "check", "draft", "check", "review"])
        self.assertEqual((r["status"], r["drafts"], r["rounds"]), ("review_failed", 2, 1))
        f = Fakes(verdicts=["fail", "pass"])
        self.go(f)
        self.assertEqual(f.order, ["draft", "check", "review", "draft", "check", "review"])

    def test_verdict_log_has_one_row_per_review(self):
        f = Fakes(verdicts=["fail", "pass"])
        self.go(f)
        rows = list(csv.reader(self.log.open(encoding="utf-8", newline="")))
        self.assertEqual(rows[0], review_loop.LOG_HEADER)
        self.assertEqual(len(rows), 3)
        self.assertEqual([r[3] for r in rows[1:]], ["fail", "pass"])
        self.assertEqual([r[2] for r in rows[1:]], ["1", "2"])
        self.assertEqual(rows[1][5], "RUN-fake1")
        self.assertTrue(rows[2][6].startswith("run:RUN-fake2"))
        self.assertEqual(len(rows[1][7]), 64)

    def test_string_check_result_goes_to_reviewer(self):
        seen = []

        def rf(pack, draft, check_result, **kw):
            seen.append(check_result)
            return {"verdict": "pass", "findings": [], "run_id": "R", "trace": "t"}
        r = review_loop.run_loop({}, lambda fb: "d", kind="pack", check_fn=lambda t: "NO CHECK",
                                 client=None, runs_dir=self.tmp, model="m", log_path=self.log,
                                 review_fn=rf)
        self.assertEqual((r["status"], seen), ("passed", ["NO CHECK"]))


@unittest.skipIf(reviewer is None, "core.reviewer not written yet")
class IndependenceTests(unittest.TestCase):
    CANARY = "CANARY-DRAFTING-7f3a"

    def test_reviewer_sees_only_built_input_in_fresh_runs(self):
        tmp = Path(tempfile.mkdtemp(prefix="ct_indep_"))
        runs = tmp / "runs"
        pack = {"function": "Finance", "figures": {"adoption": 41}}

        class Drafter:
            def __init__(s):
                s.conversation = [f"drafting prompt {self.CANARY}"]
                s.feedbacks = []

            def __call__(s, feedback):
                s.feedbacks.append(feedback)
                s.conversation.append(f"feedback handled {self.CANARY} {feedback}")
                return "Staff must comply. Adoption was 41." if feedback is None else \
                    "Staff are invited to take part. Adoption was 41."

        verdict1 = {"unsupported_claims": [], "omitted_counter_evidence": [],
                    "findings": [{"severity": "major", "type": "tone",
                                  "sentence": "Staff must comply.", "evidence": "Pack: tone rule."}],
                    "verdict": "fail"}
        verdict2 = {"unsupported_claims": [], "omitted_counter_evidence": [], "findings": [],
                    "verdict": "pass"}
        client = ScriptedClient([text_reply(json.dumps(verdict1)), text_reply(json.dumps(verdict2))])
        checks = []

        def check_fn(text):
            checks.append(text)
            return []

        drafter = Drafter()
        res = review_loop.run_loop(pack, drafter, kind="plan", check_fn=check_fn, client=client,
                                   runs_dir=runs, model="scripted-model", log_path=tmp / "log.csv")
        self.assertEqual((res["status"], res["rounds"], res["drafts"]), ("passed", 2, 2))
        self.assertEqual(len(client.bodies), 2)

        draft1, draft2 = "Staff must comply. Adoption was 41.", \
            "Staff are invited to take part. Adoption was 41."
        expected = [reviewer.build_input(pack, draft1, []),
                    reviewer.build_input(pack, draft2, [], [verdict1["findings"][0]])]
        # (a) request bodies
        for body, want in zip(client.bodies, expected):
            self.assertEqual(len(body["messages"]), 1)
            self.assertEqual(body["messages"][0]["role"], "user")
            blocks = body["messages"][0]["content"]
            text = blocks if isinstance(blocks, str) else "".join(b["text"] for b in blocks)
            self.assertEqual(text, want)
            self.assertNotIn(self.CANARY, json.dumps(body))
        body2 = json.dumps(client.bodies[1])
        self.assertIn("FINDINGS TO RE-CHECK", expected[1])
        self.assertNotIn('"verdict": "fail"', body2)
        self.assertNotIn('"verdict": "pass"', body2)
        self.assertNotIn("FINDINGS TO RE-CHECK", expected[0])
        # (b) trace files
        run_dirs = sorted(p for p in runs.iterdir() if p.is_dir())
        self.assertEqual(len(run_dirs), 2)
        tasks = []
        for rd in run_dirs:
            info = json.loads((rd / "run.json").read_text(encoding="utf-8"))
            self.assertEqual(info["agent"], "reviewer")
            tasks.append(info["task"])
            self.assertTrue(trace_mod.read_events(rd))
            for p in rd.rglob("*"):
                if p.is_file():
                    self.assertNotIn(self.CANARY, p.read_text(encoding="utf-8", errors="replace"))
        self.assertCountEqual(tasks, expected)
        # (c) separate run ids, one user message each
        rows = list(csv.reader((tmp / "log.csv").open(encoding="utf-8", newline="")))[1:]
        self.assertEqual(len({r[5] for r in rows}), 2)
        self.assertEqual({r[5] for r in rows}, {rd.name for rd in run_dirs})
        self.assertEqual(checks, [draft1, draft2])
        self.assertIn(self.CANARY, " ".join(drafter.conversation))   # the canary was in the drafter


if __name__ == "__main__":
    unittest.main()
