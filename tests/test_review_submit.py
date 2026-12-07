"""
Tests for review_submit (T35): the review result reaches the programme lead.

    python -m unittest tests.test_review_submit -v

A scripted model plays both the drafter and the Reviewer, in the order the loop calls
them. The project is a throwaway copy of named folders only.
"""

import contextlib
import csv
import io
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from core import change, review_cli, review_submit, runtime
from core.store import read_rows
from tests.test_change_v2 import CALLS, good_plan
from tests.test_runtime import ScriptedClient, text_reply

PROJECT = Path(__file__).resolve().parent.parent
COPY_DIRS = ["core", "tools", "agents", "knowledge", "rules", "data", "data_v2", "derived"]
SENTENCE = "Finance is Stalling: weekly active use is 34.0% against a target of 50"


def verdict_json(findings=()):
    findings = list(findings)
    return json.dumps({"unsupported_claims": [f["sentence"] for f in findings],
                       "omitted_counter_evidence": [], "findings": findings,
                       "verdict": "fail" if findings else "pass"})


FAIL = verdict_json([{"severity": "critical", "type": "unsupported claim", "sentence": SENTENCE,
                      "evidence": "Pack: weekly active use figure is for another period."}])
PASS = verdict_json()


class Base(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="ct_submit_test_"))
        self.addCleanup(shutil.rmtree, self.root, True)
        for d in COPY_DIRS:
            shutil.copytree(PROJECT / d, self.root / d, ignore=shutil.ignore_patterns("__pycache__", ".git"))
        self.runs = self.root / "runs"
        self.pack = change.build_pack("Finance", None, "", self.root)
        self.plan = good_plan(self.pack)

    def drafter(self, text):
        return CALLS + [text_reply(text)]

    def run_it(self, replies, function="Finance"):
        self.client = ScriptedClient(replies)
        return review_submit.run_and_submit(function, client=self.client, project_dir=self.root,
                                            runs_dir=self.runs)

    def a3_rows(self):
        return [r for r in read_rows(self.root / "data" / "approvals.csv")
                if r["approval_type"] == "A3" and r["status"] == "Pending"
                and r["requested_by"] == change.AGENT]

    def verdict_rows(self):
        path = self.root / "outputs" / "reviews" / "verdicts.csv"
        if not path.exists():
            return []
        with path.open(encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    def reviewer_bodies(self):
        return [b for b in self.client.bodies if "tools" not in b]

    def plan_card(self, apr_id):
        apr = next(r for r in read_rows(self.root / "data" / "approvals.csv") if r["approval_id"] == apr_id)
        return change.plan_card(apr, self.root)


class Paths(Base):
    def test_i_reviewer_passes_submits_and_card_is_plain_plan_card(self):
        out = self.run_it(self.drafter(self.plan) + [text_reply(PASS)])
        self.assertEqual(out["status"], "passed")
        pending = [r for r in self.a3_rows() if r["approval_id"] == out["approval_id"]]
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["item_ref"], out["plan_id"])
        card = review_submit.review_card_for(out["approval_id"], self.root)
        self.assertNotIn("REVIEW FAILED", card)
        self.assertEqual(card, self.plan_card(out["approval_id"]))        # a pass adds nothing
        stored = json.loads((self.root / "outputs" / "reviews" / f"{out['plan_id']}.json").read_text("utf-8"))
        self.assertEqual((stored["status"], stored["rounds"], stored["plan_id"]), ("passed", 1, out["plan_id"]))
        self.assertEqual(len(stored["reviewer_runs"]), 1)
        self.assertTrue(stored["reviewer_runs"][0]["trace"].startswith("run:RUN-"))
        self.assertEqual(len(self.reviewer_bodies()), 1)
        self.assertEqual(len(self.verdict_rows()), 1)

    def test_ii_reviewer_fails_twice_submits_with_review_failed_above_plan(self):
        out = self.run_it(self.drafter(self.plan) + [text_reply(FAIL)]
                          + self.drafter(self.plan) + [text_reply(FAIL)])
        self.assertEqual(out["status"], "review_failed")
        self.assertEqual(len([r for r in self.a3_rows() if r["approval_id"] == out["approval_id"]]), 1)
        card = review_submit.review_card_for(out["approval_id"], self.root)
        self.assertTrue(card.startswith("REVIEW FAILED"))
        self.assertIn(SENTENCE, card)
        plan_part = self.plan_card(out["approval_id"])
        self.assertTrue(card.endswith(plan_part))
        self.assertLess(card.index(SENTENCE), card.index(plan_part))       # findings above the plan
        self.assertEqual(len(self.reviewer_bodies()), 2)                   # at most 2 Reviewer runs
        self.assertEqual(len(self.verdict_rows()), 2)
        self.assertEqual([r["verdict"] for r in self.verdict_rows()], ["fail", "fail"])
        stored = json.loads((self.root / "outputs" / "reviews" / f"{out['plan_id']}.json").read_text("utf-8"))
        self.assertEqual((stored["status"], stored["rounds"], len(stored["reviewer_runs"])),
                         ("review_failed", 2, 2))
        self.assertEqual(stored["findings"][0]["sentence"], SENTENCE)

    def test_iii_plan_fails_check_twice_is_not_submitted(self):
        bare = self.plan.replace("[What has and has not been decided about Finance roles - sponsor to "
                                 "confirm in writing before this is sent]", "what AI is for")
        self.assertNotEqual(bare, self.plan)
        before = read_rows(self.root / "data" / "approvals.csv")
        out = self.run_it(self.drafter(bare) + self.drafter(bare))
        self.assertEqual(out["status"], "check_failed")
        self.assertIsNone(out["approval_id"])
        self.assertEqual(read_rows(self.root / "data" / "approvals.csv"), before)   # no A3 row
        self.assertEqual(self.reviewer_bodies(), [])
        self.assertEqual(self.verdict_rows(), [])
        files = list((self.root / "outputs" / "reviews").glob("unsubmitted-*.json"))
        self.assertEqual(len(files), 1)
        saved = json.loads(files[0].read_text("utf-8"))
        self.assertEqual(saved["status"], "check_failed")
        self.assertTrue(saved["check_problems"])
        self.assertEqual(list((self.root / "outputs" / "reviews").glob("PLAN-*.json")), [])

    def test_no_plan_makes_no_model_call(self):
        out = self.run_it([text_reply("never used")], function="Tax")
        self.assertEqual(out["status"], "no_plan")
        self.assertEqual(self.client.bodies, [])

    def test_names_in_plan_header_do_not_reach_the_reviewer(self):
        from core.model_client import outbound_check
        self.assertIn("Priya Shah", self.plan)                              # the header names an approver
        self.run_it(self.drafter(self.plan) + [text_reply(PASS)])
        names = runtime.blocked_names(self.root)
        self.assertEqual(len(self.reviewer_bodies()), 1)
        for body in self.client.bodies:                                     # drafter and Reviewer
            outbound_check(body, names)


class ReviewerEvidence(Base):
    def test_reviewer_gets_tool_evidence_but_no_drafting_text(self):
        from core.model_client import outbound_check
        self.run_it(self.drafter(self.plan) + [text_reply(PASS)])
        (body,) = self.reviewer_bodies()
        user = json.dumps(body["messages"], ensure_ascii=False)
        self.assertIn("theme_counts", user)                       # the drafter's tool evidence
        self.assertIn("past_decision_reasons", user)
        self.assertIn("rank", user)
        drafter_system = self.client.bodies[0]["system"]
        self.assertNotIn("Change and Enablement agent", json.dumps(body, ensure_ascii=False))
        self.assertNotIn(drafter_system[:200], json.dumps(body, ensure_ascii=False))
        self.assertNotIn("tool_use", user)                        # no drafting messages
        outbound_check(body, runtime.blocked_names(self.root))

    def test_plan_without_the_three_tools_never_reaches_the_reviewer(self):
        out = self.run_it([text_reply(self.plan), text_reply(self.plan)])
        self.assertEqual(out["status"], "check_failed")
        self.assertEqual(self.reviewer_bodies(), [])
        saved = json.loads(next((self.root / "outputs" / "reviews").glob("unsubmitted-*.json"))
                           .read_text("utf-8"))
        self.assertIn("three tools", saved["check_problems"][0])


class Cli(Base):
    def test_card_command_prints_failed_review_above_plan(self):
        out = self.run_it(self.drafter(self.plan) + [text_reply(FAIL)]
                          + self.drafter(self.plan) + [text_reply(FAIL)])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = review_cli.main(["card", out["approval_id"]], project_dir=self.root)
        self.assertEqual(code, 0)
        self.assertTrue(buf.getvalue().startswith("REVIEW FAILED"))
        self.assertIn("APPROVAL " + out["approval_id"], buf.getvalue())


if __name__ == "__main__":
    unittest.main()
