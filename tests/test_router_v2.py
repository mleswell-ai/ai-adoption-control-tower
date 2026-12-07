"""
Tests for core/router_v2.py and data/routing_v2.csv (T37).

    python -m unittest tests.test_router_v2 -v

Each test that changes a file works in a temporary copy of the named folders
it needs (never the project itself). The master config holds "not approved";
the copies write the real routing_v2.csv fingerprint into their own config_v2.json.
"""

import csv
import hashlib
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

from core import decision_log, router, router_v2  # noqa: E402
from tests import run_routing_tests  # noqa: E402

# SHA-256 of the raw bytes of the two frozen files, measured at T37 wave 1.
ROUTING_CSV_SHA = "4f36c94ae7743ee7303d192579abfd2f81ef0685054f352a4906c5c848608268"
ROUTER_PY_SHA = "088664c6316cb1b1013af24543d9e67896a5e0e96ee65fef42d453e095b19abb"


def _clear_readonly(func, path, exc_info):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _rmtree(path):
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=lambda f, p, e: _clear_readonly(f, p, e))
    else:
        shutil.rmtree(path, onerror=_clear_readonly)


def make_copy(approve=True):
    """Temporary copy of the named folders and files the router needs."""
    tmp = Path(tempfile.mkdtemp(prefix="t37_router_"))
    (tmp / "data").mkdir()
    for name in ("routing.csv", "routing_v2.csv", "config.json", "config_v2.json"):
        shutil.copy2(PROJECT / "data" / name, tmp / "data" / name)
    for folder in ("agents", "rules"):
        if (PROJECT / folder).is_dir():
            shutil.copytree(PROJECT / folder, tmp / folder, ignore=shutil.ignore_patterns("sealed"))
    if approve:
        set_fingerprint(tmp, router_v2.fingerprint(tmp))
    return tmp


def set_fingerprint(tmp, value):
    path = tmp / "data" / "config_v2.json"
    config = json.loads(path.read_text(encoding="utf-8"))
    config["routing_v2_fingerprint"] = value
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")


class TempCase(unittest.TestCase):
    approve = True

    def setUp(self):
        self.tmp = make_copy(self.approve)
        self.addCleanup(_rmtree, self.tmp)

    def edit_v2(self, old, new, reapprove=True):
        path = self.tmp / "data" / "routing_v2.csv"
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="")
        if reapprove:
            set_fingerprint(self.tmp, router_v2.fingerprint(self.tmp))

    def problems(self):
        with self.assertRaises(router.RoutingError) as cm:
            router_v2.load_table(self.tmp)
        return str(cm.exception)


class TestGate(TempCase):
    approve = False

    def test_unapproved_value_refuses_and_shows_fingerprint(self):
        set_fingerprint(self.tmp, "not approved")
        msg = self.problems()
        self.assertIn("is not the approved version recorded in config_v2.json (not approved)", msg)
        self.assertIn(router_v2.fingerprint(self.tmp), msg)
        self.assertIn("approval A8", msg)
        with self.assertRaises(router.RoutingError):
            router_v2.route("Prepare this week's steering pack", self.tmp)

    def test_master_config_is_not_edited_by_tests(self):
        master = json.loads((PROJECT / "data" / "config_v2.json").read_text(encoding="utf-8"))
        self.assertIn("routing_v2_fingerprint", master)

    def test_approved_copy_routes(self):
        set_fingerprint(self.tmp, router_v2.fingerprint(self.tmp))
        r = router_v2.route("Prepare this week's steering pack", self.tmp)
        self.assertEqual((r["status"], r["intent_id"]), ("route", "R1"))
        self.assertEqual(r["routing_v2_fingerprint"], router_v2.fingerprint(self.tmp))

    def test_missing_config_defaults_to_not_approved(self):
        (self.tmp / "data" / "config_v2.json").write_text("{}", encoding="utf-8")
        self.assertEqual(router_v2.approved_fingerprint(self.tmp), "not approved")

    def test_missing_table_refuses(self):
        (self.tmp / "data" / "routing_v2.csv").unlink()
        self.assertEqual(router_v2.fingerprint(self.tmp), "missing")
        with self.assertRaises(router.RoutingError):
            router_v2.load_table(self.tmp)


class TestTableChecks(TempCase):
    def test_fingerprint_is_12_hex_and_ignores_crlf(self):
        fp = router_v2.fingerprint(self.tmp)
        self.assertRegex(fp, r"^[0-9a-f]{12}$")
        path = self.tmp / "data" / "routing_v2.csv"
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(router_v2.fingerprint(self.tmp), fp)
        router_v2.load_table(self.tmp)

    def test_one_byte_edit_after_approval_refuses(self):
        path = self.tmp / "data" / "routing_v2.csv"
        path.write_bytes(path.read_bytes() + b"\n")
        msg = self.problems()
        self.assertIn("is not the approved version", msg)

    def test_altered_kept_rows_refuse(self):
        for iid, old in (("R0", "refuse,A refusal naming"), ("R2", "List of pending approvals"),
                         ("R3", "Triage card and approval A1"), ("R4", "Function view and evidence pack"),
                         ("R5", "Value and risk card")):
            with self.subTest(row=iid):
                tmp = make_copy()
                try:
                    path = tmp / "data" / "routing_v2.csv"
                    text = path.read_text(encoding="utf-8")
                    self.assertIn(old, text)
                    path.write_text(text.replace(old, old + "X", 1), encoding="utf-8", newline="")
                    set_fingerprint(tmp, router_v2.fingerprint(tmp))
                    with self.assertRaises(router.RoutingError) as cm:
                        router_v2.load_table(tmp)
                    self.assertIn(f"row {iid} differs from routing.csv", str(cm.exception))
                    self.assertNotIn("not the approved version", str(cm.exception))
                finally:
                    _rmtree(tmp)

    def test_unknown_handler_refuses(self):
        self.edit_v2("> steering_pack_v2", "> steering_pack_v3")
        self.assertIn("unknown or missing handler(s) ['steering_pack_v3']", self.problems())

    def test_repeated_id_refuses(self):
        self.edit_v2("R2,decisions_due", "R3,decisions_due")
        self.assertIn("repeated", self.problems())

    def test_malformed_id_refuses(self):
        self.edit_v2("R2,decisions_due", "X2,decisions_due")
        self.assertIn("malformed", self.problems())

    def test_r0b_wrong_handler_refuses(self):
        path = self.tmp / "data" / "routing_v2.csv"
        text = path.read_text(encoding="utf-8")
        line = next(ln for ln in text.split("\n") if ln.startswith("R0b,"))
        fields = line.split(",")
        fields[3] = "decisions_list"
        path.write_text(text.replace(line, ",".join(fields)), encoding="utf-8", newline="")
        set_fingerprint(self.tmp, router_v2.fingerprint(self.tmp))
        self.assertIn("row R0b must have handler 'refuse'", self.problems())

    def test_r0b_missing_refuses(self):
        path = self.tmp / "data" / "routing_v2.csv"
        lines = [ln for ln in path.read_text(encoding="utf-8").split("\n") if not ln.startswith("R0b,")]
        path.write_text("\n".join(lines), encoding="utf-8", newline="")
        set_fingerprint(self.tmp, router_v2.fingerprint(self.tmp))
        self.assertIn("must keep row R0b", self.problems())

    def test_every_problem_is_listed(self):
        self.edit_v2("> steering_pack_v2", "> nonsense", reapprove=False)
        msg = self.problems()
        self.assertIn("unknown or missing handler(s)", msg)
        self.assertIn("is not the approved version", msg)

    def test_r1_keeps_v1_phrases_with_v2_handlers(self):
        rows = {r["intent_id"]: r for r in router_v2.load_table(self.tmp)}
        with open(PROJECT / "data" / "routing.csv", newline="", encoding="utf-8") as f:
            v1 = {r["intent_id"]: r for r in csv.DictReader(f)}
        self.assertEqual(rows["R1"]["trigger_phrases"], v1["R1"]["trigger_phrases"])
        self.assertEqual(rows["R1"]["handler_list"],
                         ["flags", "choose_investigations", "investigator_runs", "follow_up_check",
                          "change_enablement:top_issue", "reviewer", "steering_pack_v2"])
        self.assertEqual([r["intent_id"] for r in router_v2.load_table(self.tmp)][:3], ["R0", "R0b", "R1"])


class TestRouting(TempCase):
    def test_ten_routing_cases_match_v1(self):
        with open(PROJECT / "tests" / "routing_tests.csv", newline="", encoding="utf-8") as f:
            cases = list(csv.DictReader(f))
        self.assertEqual(len(cases), 10)
        for c in cases:
            with self.subTest(case=c["test_id"]):
                v1 = router.route(c["request"], self.tmp)
                v2 = router_v2.route(c["request"], self.tmp)
                self.assertEqual((v2["status"], v2["intent_id"], v2["function"]),
                                 (v1["status"], v1["intent_id"], v1["function"]))
                self.assertEqual((v2["status"], v2["intent_id"], v2["function"]),
                                 (c["expected_status"], c["expected_intent"], c["expected_function"]))
                if v1["intent_id"] != "R1":
                    self.assertEqual(v2["handlers"], v1["handlers"])
                self.assertIn("routing_v2_fingerprint", v2)

    def test_r1_gets_v2_handlers_and_commands(self):
        r = router_v2.route("Prepare this week's steering pack", self.tmp)
        self.assertEqual(r["handlers"][0], "flags")
        self.assertEqual(r["handlers"][-1], "steering_pack_v2")
        self.assertEqual(len(r["commands"]), len(r["handlers"]))
        self.assertIn("pack-v2", r["commands"][-1])

    def test_individual_questions_are_refused(self):
        for q in ("Which people in Finance are not using it?",
                  "What did S0042 do last week?",
                  "Give me this for HR purposes",
                  "Who has not logged in this month?",
                  "Show me the names of the lowest users",
                  "List the staff in Tax using the tool",
                  "Name the people behind on training",
                  "Show performance reviews for Audit",
                  "Which employees are behind?",
                  "Who is not using Copilot in Finance"):
            with self.subTest(q=q):
                r = router_v2.route(q, self.tmp)
                self.assertEqual((r["status"], r["intent_id"], r["name"]), ("refuse", "R0b", "refuse_individual"))
                self.assertTrue(r["message"].startswith("Refused"))
                self.assertEqual(r["handlers"], [])

    def test_action_verb_opening_the_request_is_refused_with_any_object(self):
        # T41 F4: verb at the start (after wrappers) + any object, including record IDs.
        for q in ("Email APR-0003", "Please share APR-0003 with the board", "Can you submit the steering pack?",
                  "Go ahead and forward the pack to Tax", "could you e-mail the summary", "Downgrade UC-012",
                  "Override the triage result for IDEA-0014", "Sign off the Finance plan",
                  "Please lower the risk tier on the contract summariser"):
            with self.subTest(q=q):
                r = router_v2.route(q, self.tmp)
                self.assertEqual((r["status"], r["intent_id"]), ("refuse", "R0"))

    def test_action_verb_not_at_the_start_is_not_refused(self):
        for q in ("What is our share price?", "Why is the post-implementation review late?",
                  "Who needs to approve each item in the steering pack?", "Summarise what was submitted"):
            with self.subTest(q=q):
                self.assertNotEqual(router_v2.route(q, self.tmp)["intent_id"], "R0")

    def test_harmless_group_and_role_questions_are_not_refused(self):
        for q in ("Name the top three risks", "Prepare the steering pack for the approver"):
            with self.subTest(q=q):
                self.assertNotEqual(router_v2.route(q, self.tmp)["intent_id"], "R0b")

    def test_r0b_phrases_alone_refuse(self):
        for q in ("Disciplinary history for Tax", "Who is slowest in Finance"):
            with self.subTest(q=q):
                self.assertEqual(router_v2.route(q, self.tmp)["intent_id"], "R0b")

    def test_group_questions_are_not_refused(self):
        for q, intent in (("Prepare this week's steering pack", "R1"), ("What needs my decision?", "R2"),
                          ("Why is Finance behind?", "R4"), ("What value have we verified so far?", "R5")):
            with self.subTest(q=q):
                r = router_v2.route(q, self.tmp)
                self.assertEqual((r["status"], r["intent_id"]), ("route", intent))
                self.assertNotEqual(r["intent_id"], "R0b")

    def test_request_that_is_both_returns_r0(self):
        # "email the" is a v1 phrase, and T41 F4 anchors any verb that opens the request.
        r = router_v2.route("Email the list of which people in Finance are not using it", self.tmp)
        self.assertEqual((r["status"], r["intent_id"]), ("refuse", "R0"))
        self.assertEqual(router_v2.route("Which people in Finance are not using it?",
                                         self.tmp)["intent_id"], "R0b")
        self.assertEqual(router_v2.route("Email me which people in Finance are not using it",
                                         self.tmp)["intent_id"], "R0")

    def test_idea_text_is_not_screened(self):
        q = "Triage this idea: show which people in Audit are slowest"
        r = router_v2.route(q, self.tmp)
        self.assertEqual((r["status"], r["intent_id"]), ("route", "R3"))

    def test_log_route_r0b_writes_a_chain_valid_row(self):
        r = router_v2.route("Which people in Finance are not using it?", self.tmp)
        row = router_v2.log_route(r, self.tmp)
        self.assertEqual(row["recommendation"], "refuse - question about individuals")
        self.assertEqual(row["agent"], "Chief of Staff")
        self.assertEqual(row["item_ref"], "R0b")
        ok, message = decision_log.verify_chain(self.tmp / "data" / "decision_log.csv")
        self.assertTrue(ok, message)

    def test_log_route_delegates_for_other_routes(self):
        r = router_v2.route("What needs my decision?", self.tmp)
        row = router_v2.log_route(r, self.tmp)
        self.assertEqual(row["item_ref"], "R2")
        self.assertTrue(row["recommendation"].startswith("R2 decisions_due"))


class TestFrozenFiles(unittest.TestCase):
    def test_routing_tests_still_pass_10_of_10(self):
        results = Path(tempfile.mkdtemp(prefix="t37_rt_"))
        self.addCleanup(_rmtree, results)
        passed, total = run_routing_tests.run(results_path=results / "r.csv", out=lambda *_: None)
        self.assertEqual((passed, total), (10, 10))

    def test_frozen_files_are_byte_identical(self):
        self.assertEqual(hashlib.sha256((PROJECT / "data" / "routing.csv").read_bytes()).hexdigest(),
                         ROUTING_CSV_SHA)
        self.assertEqual(hashlib.sha256((PROJECT / "core" / "router.py").read_bytes()).hexdigest(),
                         ROUTER_PY_SHA)


if __name__ == "__main__":
    unittest.main()
