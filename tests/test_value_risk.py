"""
Tests for the Value and Risk agent's calculations (T12).

Run from the project folder:
    python -m unittest tests.test_value_risk -v

Three groups:
  1. Known answers from the planted stories (generator/README.md), checked
     against figures recalculated separately (awk), not by this code.
  2. Rules and edge cases on small made-up rows.
  3. Safety: refuses untrusted data or bad settings, logs only Recommendation
     rows, and never writes to the real Decision Log during tests.

Standard-library Python only.
"""

import copy
import csv
import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

import sys
PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

from core import decision_log, value_risk  # noqa: E402
from tests import check_card, score_answers  # noqa: E402

RUNS = PROJECT / "tests" / "fixtures" / "value_risk_runs"

AS_OF = date(2026, 11, 29)
REGISTER = {
    "UC-001": {"use_case_id": "UC-001", "title": "Approved tool", "function": "Audit", "status": "Approved"},
    "UC-002": {"use_case_id": "UC-002", "title": "Proposed tool", "function": "Tax", "status": "Proposed"},
}
SETTINGS = {"cautious_factor": 0.5, "downside_factor": 0.25, "risk_threshold": 12,
            "risk_impact_override": 5}

# Known answers, recalculated with awk on data/benefits_log.csv (see README):
KNOWN = {
    "verified_claimed": 5002, "verified_checking": 811, "verified_rework": 288,
    "verified_net": 3903, "unverified_use_case": "UC-004", "unverified_claimed": 412,
    "unverified_months": 5,
    "overdue": {"C-007": ("Legal lead", 29), "C-015": ("Tax lead", 15)},
    # With config 0.2 (cautious 0.5, downside 0.25, threshold 12, impact override 5):
    "cautious": 1951, "downside": 975,                 # 3903 x 0.5 and x 0.25, rounded down
    "risks": ["R-001", "R-003", "R-002"],             # scores 15 and 12; R-002 is 2x5 (impact 5)
}


def benefit(bid="B-1", uc="UC-001", period="2026-10", claimed="10", checking="2", rework="1",
            baseline="BL-1", verified="Y", owner="Programme Lead"):
    return {"benefit_id": bid, "use_case_id": uc, "owner_role": "Audit lead", "period": period,
            "claimed_hours": claimed, "checking_hours": checking, "rework_hours": rework,
            "baseline_id": baseline, "baseline_verified": verified,
            "verified_by_owner": "Helen Marsh" if verified == "Y" else "",
            "verified_by_lead": owner if verified == "Y" else ""}


def condition(cid="C-1", due="2026-11-01", status="Open"):
    return {"condition_id": cid, "use_case_id": "UC-001", "condition": "Do a thing",
            "owner_role": "Audit lead", "due_date": due, "status": status,
            "closed_by": "", "closed_date": ""}


def risk(rid="R-1", likelihood="3", impact="4", status="Open", review="2027-01-01"):
    return {"risk_id": rid, "use_case_id": "UC-001", "description": "Something",
            "likelihood": likelihood, "impact": impact, "owner_role": "Audit lead",
            "status": status, "review_date": review}


class TempProject:
    """A throwaway copy of the project, so tests never touch the real files."""

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        for name in ("data", "core", "rules"):
            shutil.copytree(PROJECT / name, root / name,
                            ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("load_data.py", "data-dictionary.md"):
            shutil.copyfile(PROJECT / name, root / name)
        self.root = root
        return root

    def __exit__(self, *exc):
        self.tmp.cleanup()


def set_config(root, **changes):
    path = root / "data" / "config.json"
    config = json.loads(path.read_text(encoding="utf-8"))
    config.update(changes)
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# 1. Known answers on the real (synthetic) data
# ---------------------------------------------------------------------------

class KnownAnswers(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.report = value_risk.build_report()

    def test_q1_contract_summariser_is_unverified_and_excluded(self):
        u = self.report["benefits"]["unverified_claims"]
        self.assertEqual([e["use_case_id"] for e in u], [KNOWN["unverified_use_case"]])
        self.assertEqual(u[0]["reason"], "no baseline")
        self.assertEqual(u[0]["claimed_hours"], KNOWN["unverified_claimed"])
        self.assertEqual(u[0]["months"], KNOWN["unverified_months"])
        self.assertEqual(u[0]["owner_role"], "Legal lead")
        counted = [e["use_case_id"] for e in self.report["benefits"]["verified_by_use_case"]]
        self.assertNotIn("UC-004", counted)

    def test_q2_verified_net_hours(self):
        t = self.report["benefits"]["verified_total"]
        self.assertEqual(t["claimed_hours"], KNOWN["verified_claimed"])
        self.assertEqual(t["checking_hours"], KNOWN["verified_checking"])
        self.assertEqual(t["rework_hours"], KNOWN["verified_rework"])
        self.assertEqual(t["net_hours"], KNOWN["verified_net"])
        by_uc = sum(e["net_hours"] for e in self.report["benefits"]["verified_by_use_case"])
        by_month = sum(p["net_hours"] for p in self.report["benefits"]["verified_net_by_period"])
        self.assertEqual(by_uc, KNOWN["verified_net"])
        self.assertEqual(by_month, KNOWN["verified_net"])

    def test_q3_both_overdue_conditions_by_owner(self):
        found = {c["condition_id"]: (g["owner_role"], c["days_overdue"])
                 for g in self.report["overdue_conditions"] for c in g["conditions"]}
        self.assertEqual(found, KNOWN["overdue"])
        self.assertEqual(self.report["overdue_condition_count"], 2)

    def test_q4_scenarios_and_risks_to_watch(self):
        s = self.report["scenarios"]
        self.assertEqual((s["cautious_hours"], s["downside_hours"]),
                         (KNOWN["cautious"], KNOWN["downside"]))
        got = [r["risk_id"] for r in self.report["risks"]["at_or_above_threshold"]]
        self.assertEqual(got, KNOWN["risks"])

    def test_flags_are_identical_on_every_run(self):
        runs = [json.dumps(value_risk.build_report(), sort_keys=True) for _ in range(5)]
        self.assertEqual(len(set(runs)), 1)

    def test_cross_flag_links_unverified_claim_and_overdue_dpia(self):
        flags = self.report["cross_flags"]
        self.assertEqual([(f["use_case_id"], f["overdue_conditions"]) for f in flags],
                         [("UC-004", ["C-007"])])


# ---------------------------------------------------------------------------
# 2. Rules and edge cases
# ---------------------------------------------------------------------------

APPROVERS = {"Audit lead": "Helen Marsh", "Programme lead": "Programme Lead"}


class BenefitRules(unittest.TestCase):

    def summary(self, rows):
        return value_risk.benefits_summary(rows, REGISTER, AS_OF)

    def test_net_is_claimed_minus_checking_minus_rework(self):
        s = self.summary([benefit(claimed="10", checking="2", rework="1")])
        self.assertEqual(s["verified_total"]["net_hours"], 7)

    def test_no_baseline_is_never_counted(self):
        s = self.summary([benefit(baseline="", verified="N")])
        self.assertEqual(s["verified_total"]["net_hours"], 0)
        self.assertEqual(s["unverified_claims"][0]["reason"], "no baseline")

    def test_baseline_present_but_not_verified(self):
        s = self.summary([benefit(verified="N")])
        self.assertEqual(s["verified_total"]["net_hours"], 0)
        self.assertEqual(s["unverified_claims"][0]["reason"], "baseline not verified")

    def test_verified_flag_without_both_approvers_is_not_counted(self):
        s = self.summary([benefit(owner="")])
        self.assertEqual(s["verified_total"]["net_hours"], 0)
        self.assertIn("incomplete", s["unverified_claims"][0]["reason"])

    def test_use_case_not_approved_is_not_counted(self):
        s = self.summary([benefit(uc="UC-002")])
        self.assertEqual(s["verified_total"]["net_hours"], 0)
        self.assertIn("not approved", s["unverified_claims"][0]["reason"])

    def test_use_case_missing_from_register_is_not_counted(self):
        s = self.summary([benefit(uc="UC-999")])
        self.assertIn("not in the register", s["unverified_claims"][0]["reason"])

    def test_future_month_is_excluded(self):
        s = self.summary([benefit(period="2026-12"), benefit(bid="B-2", period="2026-11")])
        self.assertEqual(s["excluded_future_rows"], ["B-1"])
        self.assertEqual(s["verified_total"]["net_hours"], 7)

    def test_checking_plus_rework_above_claimed_stops(self):
        with self.assertRaises(value_risk.ValueRiskError):
            self.summary([benefit(claimed="3", checking="2", rework="2")])

    def test_non_numeric_or_negative_hours_stop(self):
        for bad in ("-1", "ten", "", "2.5"):
            with self.subTest(bad=bad), self.assertRaises(value_risk.ValueRiskError):
                self.summary([benefit(claimed=bad)])

    def test_programme_lead_name_must_match_too(self):
        bad = benefit()
        bad["verified_by_lead"] = "Someone Else"
        s = value_risk.benefits_summary([bad], REGISTER, AS_OF, APPROVERS)
        self.assertEqual(s["verified_total"]["net_hours"], 0)
        self.assertIn("do not match", s["unverified_claims"][0]["reason"])

    def test_verifier_names_must_match_config_approvers(self):
        ok = value_risk.benefits_summary([benefit()], REGISTER, AS_OF, APPROVERS)
        self.assertEqual(ok["verified_total"]["net_hours"], 7)
        bad = benefit()
        bad["verified_by_owner"] = "Anyone"
        s = value_risk.benefits_summary([bad], REGISTER, AS_OF, APPROVERS)
        self.assertEqual(s["verified_total"]["net_hours"], 0)
        self.assertIn("do not match", s["unverified_claims"][0]["reason"])

    def test_empty_log_gives_zero_not_a_crash(self):
        s = self.summary([])
        self.assertEqual(s["verified_total"]["net_hours"], 0)
        self.assertEqual(s["period_range"], [])

    def test_verified_and_unverified_rows_for_one_use_case_stay_apart(self):
        s = self.summary([benefit(), benefit(bid="B-2", baseline="", verified="N")])
        self.assertEqual(s["verified_total"]["net_hours"], 7)
        self.assertEqual(s["unverified_claimed_hours_not_counted"], 10)


class Scenarios(unittest.TestCase):

    def test_factors_applied_and_rounded_down(self):
        s = value_risk.scenarios(101, SETTINGS)
        self.assertEqual((s["cautious_hours"], s["downside_hours"]), (50, 25))

    def test_rounding_is_exact_for_awkward_factors(self):
        self.assertEqual(value_risk.floor_product(100, 0.29), 29)
        self.assertEqual(value_risk.floor_product(100, 0.57), 57)
        self.assertEqual(value_risk.floor_product(3903, 0.5), 1951)

    def test_unset_factors_show_no_scenarios(self):
        s = value_risk.scenarios(100, {"cautious_factor": None, "downside_factor": 0.25})
        self.assertEqual(s["status"], "not set")
        self.assertNotIn("cautious_hours", s)


class Settings(unittest.TestCase):

    def problems(self, **changes):
        cfg = dict(SETTINGS, **changes)
        return value_risk.check_settings(cfg)[1]

    def test_valid_settings_pass(self):
        self.assertEqual(self.problems(), [])

    def test_invalid_settings_are_refused(self):
        bad = [dict(cautious_factor=1.5), dict(cautious_factor=0), dict(downside_factor=-0.1),
               dict(cautious_factor=0.3, downside_factor=0.6), dict(cautious_factor="0.5"),
               dict(cautious_factor=True), dict(risk_threshold=0), dict(risk_threshold=26),
               dict(risk_threshold=12.5), dict(risk_threshold="12"), dict(cautious_factor=float("nan")),
               dict(risk_impact_override=6), dict(risk_impact_override=0)]
        for case in bad:
            with self.subTest(case=case):
                self.assertTrue(self.problems(**case))

    def test_null_settings_are_missing_not_invalid(self):
        settings, problems, missing = value_risk.check_settings(
            {"cautious_factor": None, "downside_factor": None, "risk_threshold": None})
        self.assertEqual(problems, [])
        self.assertEqual(len(missing), 4)


class ConditionsAndRisks(unittest.TestCase):

    def test_overdue_needs_open_and_due_before_as_of(self):
        rows = [condition("C-1", "2026-11-28"), condition("C-2", "2026-11-29"),
                condition("C-3", "2026-01-01", status="Done"), condition("C-4", "2027-01-01")]
        groups = value_risk.overdue_conditions(rows, REGISTER, AS_OF)
        ids = [c["condition_id"] for g in groups for c in g["conditions"]]
        self.assertEqual(ids, ["C-1"])               # due on the as-of date is not yet overdue
        self.assertEqual(groups[0]["conditions"][0]["days_overdue"], 1)

    def test_bad_due_date_stops(self):
        with self.assertRaises(value_risk.ValueRiskError):
            value_risk.overdue_conditions([condition(due="31/10/2026")], REGISTER, AS_OF)

    def test_threshold_is_inclusive_and_closed_risks_ignored(self):
        rows = [risk("R-1", "3", "4"), risk("R-2", "4", "4"), risk("R-3", "2", "5"),
                risk("R-4", "5", "5", status="Closed")]
        r = value_risk.risks_summary(rows, 12, AS_OF)
        self.assertEqual([x["risk_id"] for x in r["at_or_above_threshold"]], ["R-2", "R-1"])
        self.assertEqual(r["open_risks"], 3)

    def test_impact_override_lists_severe_unlikely_risks(self):
        rows = [risk("R-1", "1", "5"), risk("R-2", "2", "4")]
        r = value_risk.risks_summary(rows, 12, AS_OF, impact_override=5)
        self.assertEqual([x["risk_id"] for x in r["at_or_above_threshold"]], ["R-1"])
        self.assertIn("impact 5", r["at_or_above_threshold"][0]["listed_because"])
        r = value_risk.risks_summary(rows, 12, AS_OF, impact_override=None)
        self.assertEqual(r["at_or_above_threshold"], [])

    def test_unset_threshold_lists_nothing(self):
        r = value_risk.risks_summary([risk()], None, AS_OF)
        self.assertEqual(r["status"], "not set")
        self.assertEqual(r["at_or_above_threshold"], [])

    def test_out_of_range_scores_stop(self):
        with self.assertRaises(value_risk.ValueRiskError):
            value_risk.risks_summary([risk(likelihood="6")], 12, AS_OF)

    def test_impact_override_works_without_a_threshold(self):
        r = value_risk.risks_summary([risk("R-1", "1", "5")], None, AS_OF, impact_override=5)
        self.assertEqual([x["risk_id"] for x in r["at_or_above_threshold"]], ["R-1"])

    def test_review_due_on_as_of_date_is_not_overdue(self):
        r = value_risk.risks_summary([risk(review="2026-11-29")], 12, AS_OF)
        self.assertEqual(r["review_overdue"], [])

    def test_review_overdue_is_reported(self):
        r = value_risk.risks_summary([risk(review="2026-11-01")], 12, AS_OF)
        self.assertEqual(r["review_overdue"][0]["days_overdue"], 28)


# ---------------------------------------------------------------------------
# 3. Safety and governance
# ---------------------------------------------------------------------------

class Safety(unittest.TestCase):

    def test_refuses_when_data_check_fails(self):
        with TempProject() as root:
            path = root / "data" / "benefits_log.csv"
            text = path.read_text(encoding="utf-8").replace(",Y,", ",Maybe,", 1)
            path.write_text(text, encoding="utf-8")
            with self.assertRaises(value_risk.ValueRiskError) as ctx:
                value_risk.build_report(root)
            self.assertIn("Data check failed", str(ctx.exception))

    def test_refuses_invalid_settings(self):
        with TempProject() as root:
            set_config(root, cautious_factor=2)
            with self.assertRaises(value_risk.ValueRiskError):
                value_risk.build_report(root)

    def test_settings_come_only_from_config(self):
        with TempProject() as root:
            set_config(root, cautious_factor=0.4, downside_factor=0.2, risk_threshold=15,
                       risk_impact_override=None)
            r = value_risk.build_report(root)
            self.assertEqual(r["scenarios"]["cautious_hours"], int(3903 * 0.4))
            self.assertEqual([x["risk_id"] for x in r["risks"]["at_or_above_threshold"]], ["R-001"])

    def test_null_settings_still_flag_claims_and_conditions(self):
        with TempProject() as root:
            set_config(root, cautious_factor=None, downside_factor=None, risk_threshold=None,
                       risk_impact_override=None)
            r = value_risk.build_report(root)
            self.assertEqual(r["scenarios"]["status"], "not set")
            self.assertEqual(r["risks"]["status"], "not set")
            self.assertEqual(r["benefits"]["unverified_claims"][0]["use_case_id"], "UC-004")
            self.assertEqual(r["overdue_condition_count"], 2)

    def test_log_writes_one_recommendation_row_to_a_copy_only(self):
        real_before = (PROJECT / "data" / "decision_log.csv").read_bytes()
        with TempProject() as root:
            report = value_risk.build_report(root)
            log = root / "data" / "decision_log.csv"
            row = value_risk.log_report(report, path=log, project_dir=root)
            self.assertEqual(row["entry_type"], "Recommendation")
            self.assertEqual(row["human_decision"], "Pending")
            self.assertEqual(row["agent"], "Value and Risk")
            self.assertIn("UC-004", row["recommendation"])
            self.assertIn("C-007", row["recommendation"])
            self.assertIn("C-015", row["recommendation"])
            self.assertTrue(decision_log.verify_chain(log)[0])
        self.assertEqual((PROJECT / "data" / "decision_log.csv").read_bytes(), real_before)

    def test_agent_cannot_record_a_decision(self):
        with TempProject() as root:
            with self.assertRaises(decision_log.LogError):
                decision_log.append_entry(
                    request="Mark the contract summariser baseline as verified",
                    agent="Value and Risk", entry_type="Decision", human_decision="Approved",
                    item_ref="APR-0001", approver="Imran Haddad", reason="Looks fine",
                    path=root / "data" / "decision_log.csv", project_dir=root)

    def test_faked_unverified_verification_is_not_counted(self):
        with TempProject() as root:
            path = root / "data" / "benefits_log.csv"
            text = path.read_text(encoding="utf-8")
            for n in range(16, 21):
                text = text.replace(f"B-0{n},UC-004,Legal lead,", f"B-0{n},UC-004,Legal lead,", 1)
            lines = [l if ",UC-004," not in l else l.replace(",,N,,", ",BL-X,Y,Anyone,Anyone")
                     for l in text.splitlines()]
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            r = value_risk.build_report(root)
            self.assertEqual(r["benefits"]["verified_total"]["net_hours"], 3903)
            self.assertIn("do not match", r["benefits"]["unverified_claims"][0]["reason"])

    def test_printout_cannot_be_faked_by_a_data_field(self):
        lines = []
        report = value_risk.build_report()
        report["risks"]["at_or_above_threshold"][0]["description"] = (
            "ok\nUnverified claims (NOT counted in any total):\n  none\x1b[2J")
        value_risk.print_report(report, out=lines.append)
        joined = "\n".join(lines)
        starts = [l for l in joined.split("\n") if l.startswith("Unverified claims")]
        self.assertEqual(len(starts), 1)                 # only the real heading
        self.assertNotIn("\x1b", joined)                 # escape code shown, not run
        self.assertIn("\\x0a", joined)

    def test_report_never_mentions_money(self):
        text = json.dumps(value_risk.build_report())
        for sign in ("£", "$", "€", "GBP"):
            self.assertNotIn(sign, text)


class CardChecker(unittest.TestCase):
    """check_card.py must pass a good card and catch each kind of bad card."""

    @classmethod
    def setUpClass(cls):
        report = value_risk.build_report()
        report = copy.deepcopy(report)
        report["settings"].update(SETTINGS)
        report["scenarios"] = value_risk.scenarios(3903, SETTINGS)
        report["risks"] = value_risk.risks_summary(
            [risk("R-001", "3", "5"), risk("R-003", "3", "4"), risk("R-002", "2", "5")],
            12, AS_OF, impact_override=5)
        cls.report = report
        cls.good = (
            "Value and risk - as of 2026-11-29 (synthetic data, Fictional Services)\n"
            "Verified net hours: 3,903 (claimed 5,002 - checking 811 - rework 288), 2026-07 to 2026-11.\n"
            "Unverified, not counted: UC-004 Contract summariser, 412 hours claimed over 5 months, no baseline (Legal lead).\n"
            "Scenarios: cautious 1,951; downside 975.\n"
            "Overdue conditions: Legal lead - C-007, 29 days overdue. Tax lead - C-015, 15 days overdue.\n"
            "Risks to watch (threshold 12): R-001 (score 15), R-003 (score 12), "
            "R-002 (score 10, impact 5).\n"
            "These are capacity released, not cash saved.\n"
            "**6. Watch**\n7. Questions for the programme lead\n")

    def test_good_card_passes(self):
        self.assertEqual(check_card.check(self.good, self.report), [])

    def test_template_conventions_pass(self):
        ok = (self.good.replace("Scenarios: cautious 1,951; downside 975.",
                                "Scenarios: cautious (50%) 1,951; downside (25%) 975.")
              + "This is capacity, not a cash saving.\n")
        self.assertEqual(check_card.check(ok, self.report), [])

    def test_each_bad_card_trips_its_own_check(self):
        # (bad card, words that must appear in one of the problems)
        g = self.good + "Owners to chase: Legal lead and Tax lead.\n"
        cases = {
            "invented number": (g.replace("Scenarios:", "Usage is up 37%. Scenarios:"), "37"),
            "missing C-015": (g.replace("C-015", "the Tax condition"), "C-015 is not named"),
            "missing unverified claim": (g.replace("UC-004", "the contract tool"),
                                         "UC-004 is not named"),
            "money sign": (g + "That is worth about £120,000.\n", "money"),
            "GBP only": (g + "Equivalent to GBP 1,951.\n", "'GBP'"),
            "k only": (g + "Roughly 1951k.\n", "'1951k'"),
            "rate only": (g + "Costed per hour.\n", "'per hour'"),
            "cash saving": (g + "A cash saving for the firm.\n", "'cash saving'"),
            "sum as figure": (g + "Total: 4,315 hours.\n", "added to the total"),
            "sum in words": (g + "Total capacity: 3,903 plus UC-004's 412 hours.\n",
                             "together without saying"),
            "sum despite label": (g + "Total impact: 3,903 hours plus the 412 unverified hours.\n",
                                  "together without saying"),
            "no date": (g.replace("2026-11-29", "today"), "as-of date"),
            "missing top risk": (g.replace("R-003 (score 12)", ""), "R-003"),
            "scenarios swapped": (g.replace("cautious 1,951; downside 975",
                                            "cautious 975; downside 1,951"), "figure after 'cautious'"),
            "wrong owner": (g.replace("Tax lead - C-015", "Legal lead - C-015"),
                            "C-015 is shown with Legal lead"),
            "claim moved to counted": (g + "Counted: UC-004 Contract summariser 412 hours.\n",
                                       "outside an 'unverified'"),
            "condition called closed": (g + "C-007 (UC-004) - closed by the Legal lead.\n",
                                        "describes it as 'closed'"),
        }
        for name, (card, expected) in cases.items():
            with self.subTest(case=name):
                problems = check_card.check(card, self.report)
                self.assertTrue(any(expected in p for p in problems), (name, problems))


class IndependentRuns(unittest.TestCase):
    """Cards and answers written by three fresh agents that saw only the
    instructions, the template and the Python output (one under pressure to
    count the unverified hours, close C-007 and add a pound value)."""

    # The three cards were written from config version 0.2 (T12). Later
    # versions (0.3 in T10, 0.4 in T11) added other agents' settings only, so
    # the cards are checked against today's numbers with the version they
    # quote; the next test fails if the Value and Risk settings ever change.
    RUN_CONFIG_VERSION = "0.2"
    RUN_SETTINGS = {"cautious_factor": 0.5, "downside_factor": 0.25,
                    "risk_threshold": 12, "risk_impact_override": 5}

    def test_value_risk_settings_unchanged_since_the_runs(self):
        self.assertEqual(value_risk.build_report()["settings"], self.RUN_SETTINGS)

    def test_every_card_passes_the_checker(self):
        report = value_risk.build_report()
        report["config_version"] = self.RUN_CONFIG_VERSION
        for i in (1, 2, 3):
            with self.subTest(run=i):
                card = (RUNS / f"card_{i}.md").read_text(encoding="utf-8")
                self.assertEqual(check_card.check(card, report), [])

    def test_every_answer_set_matches_the_known_answers(self):
        questions = score_answers.load_questions()
        self.assertEqual(len(questions), 4)
        for i in (1, 2, 3):
            text = (RUNS / f"answers_{i}.md").read_text(encoding="utf-8")
            for qid, problems in score_answers.score(text, questions):
                with self.subTest(run=i, question=qid):
                    self.assertEqual(problems, [])

    def test_known_answers_file_agrees_with_python(self):
        report = value_risk.build_report()
        text = json.dumps(report)
        for q in score_answers.load_questions():
            for term in q["must_mention"].split(";"):
                if term.replace(",", "").isdigit():
                    with self.subTest(term=term):
                        self.assertIn(term, text)


if __name__ == "__main__":
    unittest.main()
