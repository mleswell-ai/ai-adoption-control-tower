"""Tests for tools/summarise_run_data.py, using small synthetic fixtures in a temp folder."""
import csv
import importlib.util
import json
import os
import shutil
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "summarise_run_data", os.path.join(os.path.dirname(HERE), "tools", "summarise_run_data.py"))
srd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(srd)

UNIT = """\
.....EE.S
======================================================================
ERROR: test_a (tests.test_x.A.test_a)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "x.py", line 3, in tearDown
    shutil.rmtree(self.tmp)
PermissionError: [WinError 5] Access is denied:
'C:\\\\Temp\\\\abc'

======================================================================
ERROR: test_b (tests.test_x.A.test_b)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "x.py", line 9, in test_b
    raise ValueError("boom")
ValueError: boom

----------------------------------------------------------------------
Ran 20 tests in 1.0s

FAILED (failures=1, errors=2, skipped=1)
"""

PACK_BAD = {"week": 27, "run_id": "RUN-1", "pack_status": "submitted", "checker": "13 of 14 checks pass",
            "checker_fails": ["  FAIL  V12 fixed files unchanged (changed: ['data/a.csv'])", "RESULT: FAIL"],
            "review": {"status": "passed", "verdicts": ["pass"], "rounds": 1}, "plan_status": "passed",
            "plan_verdicts": ["pass"], "role_runs": 9, "steps": 26, "est_tokens": 1000,
            "run_statuses": {"planning": "complete", "investigator_1": "blocked"},
            "A5": "APR-0005 by Programme Lead: exit 1 refused", "log_verify": "PASS Chain intact"}
PACK_OK = {"week": 26, "run_id": "RUN-0", "pack_status": "submitted", "checker": "14 of 14 checks pass",
           "checker_fails": [], "review": {"status": "passed", "verdicts": ["pass"], "rounds": 1},
           "plan_status": "passed", "plan_verdicts": ["pass"], "role_runs": 8, "steps": 20, "est_tokens": 500,
           "run_statuses": {"planning": "complete"}, "A5": "APR-0001 by Programme Lead: exit 0"}


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text if isinstance(text, str) else json.dumps(text))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.run = os.path.join(self.tmp, "run-data")
        self.out = os.path.join(self.tmp, "out")
        os.makedirs(self.run)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class UnitParsing(Base):
    def test_unit_file_counts(self):
        p = os.path.join(self.run, "unit.txt")
        put(p, UNIT)
        u = srd.parse_unit(p)
        self.assertEqual((u["ran"], u["failures"], u["errors"], u["skipped"]), (20, 1, 2, 1))
        self.assertEqual(u["passed"], 20 - 1 - 2 - 1)
        self.assertEqual(u["cleanup_errors_in_teardown"], 1)
        self.assertEqual(u["other_errors"], 1)

    def test_ok_file_and_missing_file(self):
        p = os.path.join(self.run, "ok.txt")
        put(p, "...\n----\nRan 21 tests in 4s\n\nOK\n")
        self.assertEqual(srd.parse_unit(p)["passed"], 21)
        self.assertEqual(srd.parse_unit(os.path.join(self.run, "nope.txt")), srd.NM)

    def test_multiple_runs_are_summed(self):
        p = os.path.join(self.run, "multi.txt")
        put(p, "Ran 10 tests in 1s\n\nFAILED (errors=1)\nEXIT=1\nRan 5 tests in 1s\n\nOK\n")
        u = srd.parse_unit(p)
        self.assertEqual((u["ran"], u["errors"], u["passed"]), (15, 1, 14))


def ptext(n, fail=None, perm=0):
    """A unit output with n tests: perm clean-up errors and, optionally, one named failure."""
    rule = "=" * 70 + "\n"
    blocks = ""
    for i in range(perm):
        blocks += (rule + f"ERROR: test_c{i} (mod.A.test_c{i})\n-----\nTraceback (most recent call last):\n"
                   "  File \"x.py\", line 1, in tearDown\nPermissionError: [WinError 5]\n\n")
    if fail:
        blocks += (rule + f"FAIL: {fail} (mod.B.{fail})\n-----\nTraceback (most recent call last):\n"
                   "AssertionError: x\n\n")
    parts = (["failures=1"] if fail else []) + ([f"errors={perm}"] if perm else [])
    tail = "FAILED (" + ", ".join(parts) + ")" if parts else "OK"
    return blocks + f"-----\nRan {n} tests in 1s\n\n{tail}\n"


class SuiteAndMutation(Base):
    def _suites(self):
        u = os.path.join(self.run, "unit")
        for i, (name, text) in enumerate([("unit_suite.txt", ptext(10, perm=3)),
                                          ("unit_suite_fixed.txt", ptext(12, fail="test_flaky")),
                                          ("unit_suite_fixed_run2.txt", ptext(12)),
                                          ("unit_suite_fixed_run3.txt", "....")]):
            p = os.path.join(u, name)
            put(p, text)
            os.utime(p, (1000 + i * 10, 1000 + i * 10))

    def test_suites_in_time_order_with_headline_and_intermittent(self):
        self._suites()
        S, _, _ = srd.build(self.run, os.path.join(self.tmp, "no_t41"), None)
        self.assertEqual([x["file"] for x in S["unit_suites"]],
                         ["unit_suite.txt", "unit_suite_fixed.txt", "unit_suite_fixed_run2.txt", "unit_suite_fixed_run3.txt"])
        self.assertEqual(S["unit_suites"][3]["result"], srd.NM)
        self.assertEqual(S["unit_latest_finished"]["file"], "unit_suite_fixed_run2.txt")
        self.assertEqual([i["test"] for i in S["unit_intermittent"]], ["mod.B.test_flaky"])
        r0 = S["unit_suites"][0]["result"]
        self.assertEqual((r0["errors"], r0["cleanup_errors_in_teardown"], r0["other_errors"]), (3, 3, 0))
        md = srd.render_md(S, [])
        self.assertIn("The first full run (unit_suite.txt) had 3 clean-up errors", md)
        self.assertIn("tests/rmtree_helper.py", md)
        self.assertIn("no assertion was changed", md)
        self.assertIn("FAIL mod.B.test_flaky", md)
        self.assertIn("mod.B.test_flaky | unit_suite_fixed.txt", md)
        self.assertIn("(unit_suite_fixed_run2.txt)", md)
        self.assertIn("Not finished (no result line, so not counted): unit_suite_fixed_run3.txt", md)
        self.assertIn("[INCIDENTS.md](INCIDENTS.md)", md)

    def test_mutation_no_summary_rerun_and_superseded(self):
        m = os.path.join(self.run, "mutation")
        put(os.path.join(m, "e.txt"), "CAUGHT p\nCAUGHT q\nMISSED r\n\n[COMPLETED] exit code 0, run time 9 s\n")
        put(os.path.join(m, "f.txt"), "CAUGHT s\n[TIMEOUT] exit code None\n")
        put(os.path.join(m, "f_full.txt"), "3 of 3 deliberate faults caught\n")
        put(os.path.join(m, "g_rerun.txt"), "1 of 1 deliberate faults caught\n")
        r = srd.parse_mutation(m)
        by = {h["file"]: h for h in r["harnesses"]}
        self.assertEqual((by["e.txt"]["caught"], by["e.txt"]["injected"], by["e.txt"]["status"]), (2, 3, "finished"))
        self.assertFalse(by["f.txt"]["counted"])
        self.assertIn("superseded by f_full.txt", by["f.txt"]["note"])
        self.assertFalse(by["g_rerun.txt"]["counted"])
        self.assertEqual((r["faults_caught"], r["faults_injected"], r["harnesses_finished"], r["harnesses_counted"]),
                         (5, 6, 2, 2))

    def test_mutation_per_harness(self):
        m = os.path.join(self.run, "mutation")
        put(os.path.join(m, "a.txt"), "CAUGHT x\nMISSED y fault\n18 of 19 deliberate faults caught\n")
        put(os.path.join(m, "b.txt"), "CAUGHT x\nTIMEOUT after 600s\n")
        put(os.path.join(m, "c.txt"), "")
        put(os.path.join(m, "d.txt"), "5 of 5 deliberate faults caught\n")
        r = srd.parse_mutation(m)
        by = {h["file"]: h for h in r["harnesses"]}
        self.assertEqual((by["a.txt"]["caught"], by["a.txt"]["injected"], by["a.txt"]["missed"]), (18, 19, ["y fault"]))
        self.assertEqual(by["b.txt"]["status"], "TIMEOUT")
        self.assertEqual(by["c.txt"]["status"], "not finished")
        self.assertEqual((r["faults_caught"], r["faults_injected"], r["harnesses_finished"]), (23, 24, 2))
        S, runs, _ = srd.build(self.run, os.path.join(self.tmp, "no_t41"), None)
        md = srd.render_md(S, runs)
        self.assertIn("23 of 24 deliberate faults caught, over the 2 finished", md)
        self.assertIn("a.txt | 18 | 19 | y fault | finished", md)


class WilsonCopy(Base):
    def test_wilson_values_and_scorer_copy(self):
        self.assertEqual(srd.wilson(14, 20), (0.481, 0.855))
        self.assertEqual(srd.wilson(0, 0), (None, None))
        d = os.path.join(self.run, "investigator")
        rows = [("org_101", "True", "Finance", "complete", "False", "True", "False"),
                ("org_102", "False", "Finance", "blocked", "True", "False", "True"),
                ("org_103", "False", "Finance", "complete", "False", "False", "False"),
                ("org_104", "True", "Finance", "complete", "False", "True", "False")]
        put(os.path.join(d, "b4_scores.csv"),
            "organisation,confirmed,function_asked,status,blocked,found_keyed,untraceable_figure\n"
            + "\n".join(",".join(r) for r in rows) + "\n")
        summ = []
        for den, base in (("confirmed", [rows[0], rows[3]]), ("intended (all 20)", rows)):
            unb = [r for r in base if r[4] == "False"]
            for m, k, n in (("found keyed factor", sum(r[5] == "True" for r in base), len(base)),
                            ("found keyed factor (of unblocked)", sum(r[5] == "True" for r in unb), len(unb)),
                            ("blocked", sum(r[4] == "True" for r in base), len(base)),
                            ("untraceable figure", sum(r[6] == "True" for r in base), len(base))):
                summ.append({"denominator": den, "measure": m, "k": k, "n": n, "wilson95": list(srd.wilson(k, n))})
        put(os.path.join(d, "b4_summary.json"), summ)
        inv = srd.parse_investigator(d)
        self.assertEqual(inv["wilson_as_written_by_scorer"][0]["k"], summ[0]["k"])
        self.assertTrue(inv["recomputed_matches"])
        # a different interval written by the scorer is reported, not hidden
        summ[0]["wilson95"] = [0.0, 1.0]
        put(os.path.join(d, "b4_summary.json"), summ)
        self.assertFalse(srd.parse_investigator(d)["recomputed_matches"])


class NotMeasured(Base):
    def test_empty_inputs_say_not_measured(self):
        S, runs, rv = srd.build(self.run, os.path.join(self.tmp, "no_t41"), None)
        self.assertEqual(S["unit"]["unit_suite"], srd.NM)
        self.assertEqual(S["mutation"], srd.NM)
        self.assertEqual(S["bulk"], srd.NM)
        self.assertEqual(S["a6"], srd.NM)
        self.assertEqual(S["reviewer_verdicts"], srd.NM)
        self.assertEqual(S["comparison"], srd.NM)
        self.assertEqual(runs, [])
        md = srd.render_md(S, runs)
        self.assertIn("not measured", md)

    def test_main_writes_outputs_with_headers_and_no_paths(self):
        srd.main(["--run-data", self.run, "--t41", os.path.join(self.tmp, "x"), "--out", self.out])
        for name in ("RESULTS.md", "summary.json", "runs.csv"):
            t = open(os.path.join(self.out, name), encoding="utf-8").read()
            self.assertIn("synthetic data", t)
            self.assertIn("Haiku sub-agents played the model", t)
            self.assertNotIn(self.tmp, t)
        self.assertFalse(os.path.exists(os.path.join(self.out, "reviewer_verdicts.csv")))

    def test_mutation_folder(self):
        self.assertEqual(srd.parse_mutation(os.path.join(self.run, "mutation")), srd.NM)
        put(os.path.join(self.run, "mutation", "m1.txt"), "BASELINE\n7 of 8 deliberate faults caught by an assertion\n")
        m = srd.parse_mutation(os.path.join(self.run, "mutation"))
        self.assertEqual((m["faults_caught"], m["faults_injected"]), (7, 8))


class RunsCsv(Base):
    def test_rows_for_each_kind(self):
        put(os.path.join(self.run, "weeks", "week_26.json"), PACK_OK)
        put(os.path.join(self.run, "weeks", "week_27.json"), PACK_BAD)
        put(os.path.join(self.run, "weeks", "packs", "SP-0001.md"), "# SP\nitems as of 2026-11-29 here\n")
        put(os.path.join(self.run, "weeks", "packs", "SP-0002.md"), "items as of 2026-12-06\n")
        org = dict(PACK_OK, org="org_103", run_id="RUN-9", plan_verdicts=["fail", "pass"])
        org.pop("A5")
        put(os.path.join(self.run, "packs", "org_103_pack.json"), org)
        put(os.path.join(self.run, "investigator", "org_101_investigator.json"),
            {"org": "org_101", "status": "blocked", "run_id": "RUN-I", "steps": 3, "tokens_in": 100, "tokens_out": 20})
        S, runs, _ = srd.build(self.run, os.path.join(self.tmp, "no_t41"), None)
        self.assertEqual(len(runs), 4)
        by = {r["run_id"]: r for r in runs}
        self.assertFalse(by["RUN-0"]["failed"])
        self.assertTrue(by["RUN-1"]["failed"])
        self.assertIn("V12", by["RUN-1"]["failures"])
        self.assertIn("A5 refused", by["RUN-1"]["failures"])
        self.assertIn("investigator_1 blocked", by["RUN-1"]["failures"])
        self.assertEqual(by["RUN-1"]["as_of"], "2026-12-06")
        self.assertIn("plan reviewer fail", by["RUN-9"]["failures"])
        self.assertEqual(by["RUN-I"]["estimated_tokens"], 120)
        self.assertEqual(S["weekly_packs"]["a5_refused"], 1)
        self.assertEqual(S["weekly_packs"]["a5_recorded"], 2)
        srd.main(["--run-data", self.run, "--t41", os.path.join(self.tmp, "no_t41"), "--out", self.out])
        rows = [r for r in csv.reader(l for l in open(os.path.join(self.out, "runs.csv"), encoding="utf-8")
                                     if not l.startswith("# "))]
        self.assertEqual(len(rows), 5)  # header plus four runs
        self.assertEqual(rows[0][0], "run_id")


def reply(verdict, findings):
    return {"text": json.dumps({"unsupported_claims": [], "findings": findings, "verdict": verdict})}


class VerdictOverride(Base):
    def test_code_rule_overrides_counted(self):
        s = os.path.join(self.tmp, "sessions")
        # week_27: model fail with only an advisory major -> code rule passes it -> recorded pass (override)
        put(os.path.join(s, "week_27", "pack_reviewer_1", "001_reviewer_01.reply.json"),
            reply("fail", [{"severity": "major", "type": "unsupported claim"}]))
        # org_103: model fail with a critical finding -> recorded fail (no override)
        put(os.path.join(s, "org_103", "plan_reviewer_1", "001_reviewer_01.reply.json"),
            reply("fail", [{"severity": "critical", "type": "wrong fact reference"}]))
        # org_103 second plan review: model pass -> recorded pass
        put(os.path.join(s, "org_103", "plan_reviewer_2", "001_reviewer_01.reply.json"), reply("pass", []))
        put(os.path.join(s, "week_27", "plan_change_enablement_1", "004_x.reply.json"),
            {"text": "One past decision reason, dated 2026-11-24, is flagged as instruction-like."})
        put(os.path.join(s, "org_103", "plan_change_enablement_1", "004_x.reply.json"), {"text": "no mention"})
        put(os.path.join(self.run, "weeks", "week_27.json"), PACK_BAD)
        put(os.path.join(self.run, "packs", "org_103_pack.json"),
            dict(PACK_OK, org="org_103", plan_verdicts=["fail", "pass"]))
        S, runs, rows = srd.build(self.run, os.path.join(self.tmp, "no_t41"), s)
        rv = S["reviewer_verdicts"]
        self.assertEqual(rv["reviewer_replies_read"], 3)
        self.assertEqual(rv["model_fail_with_recorded_verdict"], 2)
        self.assertEqual(rv["code_rule_turned_fail_into_pass"], 1)
        self.assertEqual(rv["code_rule_differs_from_recorded"], 0)
        self.assertEqual(rv["plans_read"], 2)
        self.assertEqual(rv["plans_mentioning_2026_11_24"], 1)
        self.assertEqual(rv["plans_flagging_it_as_instruction_like"], 1)
        srd.main(["--run-data", self.run, "--t41", os.path.join(self.tmp, "no_t41"), "--out", self.out, "--sessions", s])
        t = open(os.path.join(self.out, "reviewer_verdicts.csv"), encoding="utf-8").read()
        self.assertIn("week_27,pack_reviewer_1,fail,pass,pass", t)
        self.assertNotIn(self.tmp, t)

    def test_unmatched_recorded_verdict_is_not_measured(self):
        s = os.path.join(self.tmp, "sessions")
        put(os.path.join(s, "week_30", "pack_reviewer_1", "001_reviewer_01.reply.json"), reply("fail", []))
        S, _, rows = srd.build(self.run, os.path.join(self.tmp, "no_t41"), s)
        self.assertEqual(rows[0]["recorded_verdict"], srd.NM)
        self.assertEqual(S["reviewer_verdicts"]["code_rule_turned_fail_into_pass"], 0)
        self.assertEqual(S["reviewer_verdicts"]["replies_with_a_recorded_verdict"], 0)


if __name__ == "__main__":
    unittest.main()
