"""
Tests for the Adoption Analyst calculations (T10).

Run from the project folder:   python -m unittest tests.test_adoption -v

Two kinds of test:
1. Known answers from the planted stories in generator/README.md, on the real
   synthetic data (Finance stalls, Tax leads, Finance worry rises).
2. Edge cases on tiny made-up data in a temporary folder, so each rule is
   tested on its own: insufficient data, missing settings, small groups,
   a firm-wide dip, a function that has simply settled, ties, rounding.

Standard-library Python only.
"""

import csv
import json
import re
import shutil
import sys
import tempfile
import unittest
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

from core import adoption  # noqa: E402

SETTINGS = {
    "adoption_target": 50,
    "stall_rule": {"block_weeks": 4, "min_fall_points": 3, "min_falling_blocks": 2,
                   "min_gap_to_rest_points": 5},
    "sentiment_threshold": {"lookback_months": 3, "min_change": 0.3, "min_se_multiple": 2,
                            "min_gap_to_rest": 0.3},
    "min_group_size": 10,
}


def find(groups, name):
    return next(g for g in groups if g["group"] == name)


# ---------------------------------------------------------------------------
# 1. Known answers on the real synthetic data
# ---------------------------------------------------------------------------

class PlantedStories(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = adoption.analyse(PROJECT)
        cls.u = cls.r["usage"]["groups"]

    def test_window_and_as_of(self):
        self.assertEqual(self.r["as_of_date"], "2026-11-29")
        self.assertEqual(self.r["usage"]["latest_block"]["weeks"], "23 to 26")
        self.assertEqual(self.r["usage"]["previous_block"]["weeks"], "19 to 22")
        self.assertTrue(self.r["synthetic_data"])

    def test_finance_is_the_only_stall(self):
        self.assertEqual(self.r["headlines"]["stalling"], ["Finance"])
        fin = find(self.u, "Finance")
        self.assertEqual((fin["latest_rate_pct"], fin["previous_rate_pct"], fin["change_points"]),
                         (34.0, 39.4, -5.4))
        # Planted from week 14; the 4-week blocks date it to the block starting week 15.
        self.assertEqual(fin["stalling_since_week"], 15)
        self.assertEqual(fin["stalling_since_date"], "2026-09-07")
        self.assertLessEqual(abs(fin["stalling_since_week"] - 14), 2)

    def test_tax_leads_with_champions(self):
        self.assertEqual(self.r["headlines"]["leading"], ["Tax"])
        self.assertEqual(find(self.u, "Tax")["latest_rate_pct"], 61.5)
        tax = next(c for c in self.r["champions"] if c["function"] == "Tax")
        self.assertEqual(tax["coverage_pct"], 10.0)
        self.assertEqual((tax["champion_active_rate_pct"], tax["other_staff_active_rate_pct"]),
                         (71.9, 60.3))

    def test_figures_match_generator_readme(self):
        # generator/README.md story 1 and 2 figures, computed independently by check_stories.py
        rates = {g["group"]: g["latest_rate_pct"] for g in self.u}
        others = {k: v for k, v in rates.items() if k != "Finance"}
        self.assertEqual(min(others.values()), 42.5)
        self.assertEqual(sorted(rates.values())[-2], 56.8)

    def test_finance_sentiment_shift(self):
        fin = find(self.r["sentiment"]["groups"], "Finance")
        self.assertEqual(self.r["sentiment"]["latest_month"], "2026-11")
        self.assertEqual(self.r["sentiment"]["earlier_month"], "2026-08")
        w = fin["measures"]["worry"]
        self.assertEqual((w["earlier"], w["latest"], w["rest_of_firm_latest"]), (3.34, 3.95, 3.03))
        self.assertEqual(fin["measures"]["feel_safe"]["latest"], 2.78)
        self.assertEqual(fin["measures"]["feel_safe"]["rest_of_firm_latest"], 3.49)
        self.assertIn("worry", fin["shifts_of_concern"])
        self.assertEqual(sorted(fin["shifts_of_concern"]), ["feel_safe", "see_value", "worry"])
        self.assertEqual(list(self.r["headlines"]["sentiment_shifts_of_concern"]), ["Finance"])
        # each flagged change is at least twice its standard error
        for m in fin["shifts_of_concern"]:
            v = fin["measures"][m]
            self.assertGreaterEqual(abs(v["change"]), 2 * v["standard_error"])

    def test_firm_wide_improvement_is_not_hidden(self):
        # Found by independent QA re-check: Audit confidence rose +0.48 but was
        # labelled "No notable shift" because Audit stayed close to the firm.
        audit = find(self.r["sentiment"]["groups"], "Audit")
        self.assertEqual(audit["measures"]["confidence"]["flag"],
                         "Improved in line with the rest of the firm")

    def test_legal_slow_decline_is_watch(self):
        self.assertEqual(self.r["headlines"]["watch"], ["Legal"])
        legal = find(self.u, "Legal")
        self.assertEqual((legal["latest_rate_pct"], legal["gap_to_rest_points"]), (42.5, -8.2))

    def test_largest_fall_and_rise(self):
        h = self.r["headlines"]
        self.assertEqual(h["largest_fall"], {"group": "Finance", "change_points": -5.4})
        self.assertEqual(h["largest_rise"],
                         {"group": "Business Development and Marketing", "change_points": 2.3})

    def test_changes_add_up_on_the_page(self):
        for g in self.u:
            self.assertAlmostEqual(g["latest_rate_pct"] - g["previous_rate_pct"],
                                   g["change_points"], places=6)

    def test_no_function_above_90(self):
        for g in self.u:
            for b in g["block_rates_pct"]:
                self.assertLess(b["rate_pct"], 90)

    def test_no_individual_data_in_output(self):
        text = json.dumps(self.r) + json.dumps(adoption.analyse_roles("Finance", PROJECT))
        self.assertIsNone(re.search(r"\bS\d{4}\b", text), "a staff ID leaked")
        self.assertIsNone(re.search(r"\bP\d{5}\b", text), "a response ID leaked")

    def test_roles_cannot_be_worked_out_by_subtraction(self):
        # Found by independent QA: two hidden groups of 1 and 2 could be recovered
        # together. Now hidden groups must total at least 10 against the function
        # totals shown on the main card, in every function.
        main = adoption.analyse(PROJECT)
        hc = {g["group"]: g["headcount"] for g in main["usage"]["groups"]}
        n = {g["group"]: (g["responses_latest"], g["responses_earlier"])
             for g in main["sentiment"]["groups"]}
        for fn in hc:
            roles = adoption.analyse_roles(fn, PROJECT)
            shown = [g for g in roles["usage"]["groups"] if "headcount" in g]
            hidden = [g for g in roles["usage"]["groups"] if "headcount" not in g]
            if hidden:
                self.assertGreaterEqual(hc[fn] - sum(g["headcount"] for g in shown), 10, fn)
            for g in hidden:
                self.assertEqual(set(g), {"group", "status"}, "a hidden group still shows numbers")
            s_shown = [g for g in roles["sentiment"]["groups"] if "measures" in g]
            if len(s_shown) < len(roles["sentiment"]["groups"]):
                for i in (0, 1):
                    self.assertGreaterEqual(
                        n[fn][i] - sum((g["responses_latest"], g["responses_earlier"])[i]
                                       for g in s_shown), 10, fn)
            for g in s_shown:
                self.assertGreaterEqual(min(g["responses_latest"], g["responses_earlier"]), 10)

    def test_no_false_unknown_staff(self):
        # Found by Adoption Analyst run 4: the role view counted other functions'
        # staff as "unknown". Both views must report 0 on clean data.
        self.assertEqual(self.r["usage"]["usage_rows_for_unknown_staff"], 0)
        roles = adoption.analyse_roles("Finance", PROJECT)
        self.assertEqual(roles["usage"]["usage_rows_for_unknown_staff"], 0)

    def test_unknown_function_is_refused(self):
        with self.assertRaises(adoption.AdoptionError):
            adoption.analyse_roles("Marketing", PROJECT)

    def test_threshold_choice_is_stable(self):
        # Finance is the only stall across the neighbouring thresholds 2-5 / 3-15.
        for row in adoption.sensitivity(PROJECT, falls=(2, 3, 5), gaps=(5, 10, 15)):
            self.assertEqual(row["stalling"], ["Finance"], row)

    def test_fingerprint_present(self):
        self.assertRegex(self.r["data_fingerprint"], r"^[0-9a-f]{12}$")

    def test_deterministic(self):
        self.assertEqual(json.dumps(adoption.analyse(PROJECT)), json.dumps(self.r))


# ---------------------------------------------------------------------------
# 2. Edge cases on tiny made-up data
# ---------------------------------------------------------------------------

class Fixture:
    """Builds a temporary project folder with chosen weekly rates."""

    def __init__(self, functions, weeks=12, pulse=None, settings=None, as_of=None):
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / "data").mkdir()
        staff, usage = [], []
        sid = 0
        start = date(2026, 6, 1)
        as_of = as_of or (start + timedelta(weeks=weeks, days=-1)).isoformat()
        cfg = {"version": "test", "organisation": "Test", "as_of_date": as_of}
        cfg.update(settings or SETTINGS)
        (self.dir / "data" / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
        for name, spec in functions.items():
            hc, rates = spec["headcount"], spec["rates"]
            ids = []
            for i in range(hc):
                sid += 1
                ids.append(f"S{sid:04d}")
                staff.append({"staff_id": ids[-1], "function": name,
                              "role_level": spec.get("level", "Associate"), "location": "London",
                              "is_champion": "Y" if i < spec.get("champions", 0) else "N"})
            for w in range(1, weeks + 1):
                users = round(rates[w - 1] * hc / 100)
                for i, s in enumerate(ids):
                    used = i < users
                    usage.append({"staff_id": s, "week_no": w,
                                  "week_start": (start + timedelta(weeks=w - 1)).isoformat(),
                                  "used_ai": "Y" if used else "N", "active_days": 2 if used else 0})
        self._write("staff.csv", staff)
        self._write("usage_weekly.csv", usage)
        self._write("pulse_monthly.csv", pulse if pulse is not None else self._pulse(functions))

    def _pulse(self, functions):
        rows, n = [], 0
        for name in functions:
            for month in ("2026-04", "2026-07"):
                for _ in range(12):
                    n += 1
                    rows.append({"response_id": f"P{n:05d}", "month": month, "function": name,
                                 "role_level": "Associate", "confidence": 3, "feel_safe": 3,
                                 "worry": 3, "pressure": 3, "see_value": 3})
        return rows

    def _write(self, name, rows):
        cols = list(rows[0]) if rows else ["response_id", "month", "function", "role_level"]
        with open(self.dir / "data" / name, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)


def flat(v, n=12):
    return [v] * n


class EdgeCases(unittest.TestCase):
    def run_fixture(self, functions, **kw):
        fx = Fixture(functions, **kw)
        try:
            return adoption.analyse(fx.dir)
        finally:
            fx.close()

    def test_settled_function_below_target_is_not_stalling(self):
        r = self.run_fixture({"A": {"headcount": 100, "rates": flat(40)},
                              "B": {"headcount": 100, "rates": flat(60)}})
        a = find(r["usage"]["groups"], "A")
        # Far below the rest but not falling: Watch, never Stalling.
        self.assertEqual(a["status"], "Watch")

    def test_firm_wide_dip_is_not_a_stall(self):
        # Both fall by 10 points; A is below target but not far below the rest.
        r = self.run_fixture({"A": {"headcount": 100, "rates": [55] * 8 + [45] * 4},
                              "B": {"headcount": 100, "rates": [58] * 8 + [48] * 4}})
        self.assertEqual(r["headlines"]["stalling"], [])

    def test_real_stall_is_flagged_with_start_week(self):
        r = self.run_fixture({"A": {"headcount": 100, "rates": [50] * 4 + [40] * 4 + [30] * 4},
                              "B": {"headcount": 100, "rates": flat(60, 12)}}, weeks=12)
        a = find(r["usage"]["groups"], "A")
        self.assertEqual(a["status"], "Stalling")
        self.assertEqual(a["stalling_since_week"], 5)

    def test_at_or_above_target_never_stalls(self):
        r = self.run_fixture({"A": {"headcount": 100, "rates": [80] * 8 + [50] * 4},
                              "B": {"headcount": 100, "rates": flat(70)}})
        a = find(r["usage"]["groups"], "A")
        self.assertEqual(a["latest_rate_pct"], 50.0)
        self.assertEqual(a["status"], "On target")

    def test_no_leader_when_all_below_target(self):
        r = self.run_fixture({"A": {"headcount": 100, "rates": flat(30)},
                              "B": {"headcount": 100, "rates": flat(40)}})
        self.assertEqual(r["headlines"]["leading"], [])

    def test_joint_leaders(self):
        r = self.run_fixture({"A": {"headcount": 100, "rates": flat(60)},
                              "B": {"headcount": 100, "rates": flat(60)}})
        self.assertEqual(sorted(r["headlines"]["leading"]), ["A", "B"])

    def test_small_function_stops_the_analysis(self):
        # Found by independent QA: a hidden function could be worked out from the
        # firm and rest-of-firm figures, so the analysis refuses instead.
        with self.assertRaises(adoption.AdoptionError) as e:
            self.run_fixture({"A": {"headcount": 100, "rates": flat(60)},
                              "Tiny": {"headcount": 6, "rates": flat(50)}})
        self.assertIn("Tiny", str(e.exception))

    def test_too_few_weeks_is_insufficient(self):
        # 11 weeks is two full blocks, but a stall needs falls in 2 blocks, so 3 blocks.
        with self.assertRaises(adoption.AdoptionError) as e:
            self.run_fixture({"A": {"headcount": 100, "rates": flat(50, 11)}}, weeks=11)
        self.assertIn("insufficient data", str(e.exception))

    def test_as_of_date_cuts_off_later_weeks(self):
        r = self.run_fixture({"A": {"headcount": 100, "rates": [60] * 12 + [10] * 4},
                              "B": {"headcount": 100, "rates": flat(60, 16)}},
                             weeks=16, as_of="2026-08-23")   # week 12 ends 2026-08-23
        self.assertEqual(r["usage"]["latest_block"]["weeks"], "9 to 12")
        self.assertEqual(find(r["usage"]["groups"], "A")["latest_rate_pct"], 60.0)
        self.assertEqual(r["sentiment"]["latest_month"], "2026-07")

    def test_as_of_after_data_ends_is_refused(self):
        # Found by independent QA: a card dated long after the data looked current.
        with self.assertRaises(adoption.AdoptionError) as e:
            self.run_fixture({"A": {"headcount": 100, "rates": flat(50)},
                              "B": {"headcount": 100, "rates": flat(50)}}, as_of="2030-01-01")
        self.assertIn("after the usage data ends", str(e.exception))

    def test_part_week_is_left_out(self):
        # as_of mid-week 12: only weeks 1 to 11 are complete, too few for three blocks
        with self.assertRaises(adoption.AdoptionError) as e:
            self.run_fixture({"A": {"headcount": 100, "rates": flat(50)}}, as_of="2026-08-19")
        self.assertIn("insufficient data", str(e.exception))

    def test_bad_usage_values_stop_the_analysis(self):
        # Found by independent QA: duplicates pushed rates over 100% and lower-case
        # "y" counted as non-use, with no warning.
        for change in ("duplicate", "lowercase"):
            fx = Fixture({"A": {"headcount": 20, "rates": flat(50)}})
            try:
                path = fx.dir / "data" / "usage_weekly.csv"
                with open(path, encoding="utf-8") as f:
                    rows = list(csv.DictReader(f))
                if change == "duplicate":
                    rows.append(dict(rows[0]))
                else:
                    rows[0]["used_ai"] = "y"
                fx._write("usage_weekly.csv", rows)
                with self.assertRaises(adoption.AdoptionError):
                    adoption.analyse(fx.dir)
            finally:
                fx.close()

    def test_bad_pulse_row_is_ignored_not_a_crash(self):
        pulse = Fixture._pulse(None, {"A": 0, "B": 0})
        pulse.append({"response_id": "P99999", "month": "", "function": "A",
                      "role_level": "", "confidence": "", "feel_safe": "", "worry": "",
                      "pressure": "", "see_value": ""})
        r = self.run_fixture({"A": {"headcount": 100, "rates": flat(50)},
                              "B": {"headcount": 100, "rates": flat(50)}}, pulse=pulse)
        self.assertEqual(r["sentiment"]["invalid_rows_ignored"], 1)

    def test_bad_month_and_mismatched_week_are_caught(self):
        pulse = Fixture._pulse(None, {"A": 0, "B": 0})
        pulse.append(dict(pulse[0], response_id="P99998", month="2026-13"))
        r = self.run_fixture({"A": {"headcount": 100, "rates": flat(50)},
                              "B": {"headcount": 100, "rates": flat(50)}}, pulse=pulse)
        self.assertEqual(r["sentiment"]["invalid_rows_ignored"], 1)
        fx = Fixture({"A": {"headcount": 20, "rates": flat(50)}})
        try:
            path = fx.dir / "data" / "usage_weekly.csv"
            with open(path, encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            rows[1]["week_start"] = "2026-06-02"      # week 1 now has two start dates
            fx._write("usage_weekly.csv", rows)
            with self.assertRaises(adoption.AdoptionError):
                adoption.analyse(fx.dir)
        finally:
            fx.close()

    def test_min_group_size_cannot_be_lowered(self):
        with self.assertRaises(adoption.AdoptionError):
            self.run_fixture({"A": {"headcount": 100, "rates": flat(50)}},
                             settings=dict(SETTINGS, min_group_size=1))

    def test_one_off_dip_is_not_a_stall(self):
        # Fell 10 points in the latest block only: below target and far below the
        # rest, but not a sustained fall (needs 2 falling blocks), so Watch.
        r = self.run_fixture({"A": {"headcount": 100, "rates": [45] * 8 + [35] * 4},
                              "B": {"headcount": 100, "rates": flat(60, 12)}}, weeks=12)
        self.assertEqual(find(r["usage"]["groups"], "A")["status"], "Watch")

    def test_role_view_two_tiny_groups_hide_a_third(self):
        # Partner 3 and Director 4 total 7, under 10: a third group must be hidden.
        fx = Fixture({"A": {"headcount": 60, "rates": flat(50)},
                      "B": {"headcount": 50, "rates": flat(50)}})
        try:
            path = fx.dir / "data" / "staff.csv"
            with open(path, encoding="utf-8") as f:
                staff = list(csv.DictReader(f))
            levels = ["Partner"] * 3 + ["Director"] * 4 + ["Manager"] * 12 + ["Associate"] * 41
            for s, lvl in zip([s for s in staff if s["function"] == "A"], levels):
                s["role_level"] = lvl
            fx._write("staff.csv", staff)
            roles = adoption.analyse_roles("A", fx.dir)
            hidden = [g["group"] for g in roles["usage"]["groups"] if "headcount" not in g]
            self.assertEqual(sorted(hidden), ["Director", "Manager", "Partner"])
        finally:
            fx.close()

    def test_missing_settings_stop_the_analysis(self):
        bad = dict(SETTINGS, stall_rule=None)
        with self.assertRaises(adoption.AdoptionError) as e:
            self.run_fixture({"A": {"headcount": 100, "rates": flat(50)}}, settings=bad)
        self.assertIn("stall_rule", str(e.exception))

    def test_out_of_range_settings_are_refused(self):
        for bad in (dict(SETTINGS, adoption_target=150), dict(SETTINGS, min_group_size=0),
                    dict(SETTINGS, adoption_target=True)):
            with self.assertRaises(adoption.AdoptionError):
                self.run_fixture({"A": {"headcount": 100, "rates": flat(50)}}, settings=bad)

    def test_missing_comparison_month_is_insufficient(self):
        pulse = [{"response_id": f"P{i:05d}", "month": "2026-07", "function": "A",
                  "role_level": "Associate", "confidence": 3, "feel_safe": 3, "worry": 3,
                  "pressure": 3, "see_value": 3} for i in range(20)]
        r = self.run_fixture({"A": {"headcount": 100, "rates": flat(50)}}, pulse=pulse)
        self.assertIn("comparison month", r["sentiment"]["insufficient"])
        self.assertEqual(r["headlines"]["sentiment_shifts_of_concern"], {})

    def test_small_pulse_group_is_suppressed(self):
        pulse = []
        for i, (fn, month) in enumerate([("A", m) for m in ("2026-04", "2026-07") for _ in range(12)]
                                        + [("B", m) for m in ("2026-04", "2026-07") for _ in range(4)]):
            pulse.append({"response_id": f"P{i:05d}", "month": month, "function": fn,
                          "role_level": "Associate", "confidence": 3, "feel_safe": 3, "worry": 3,
                          "pressure": 3, "see_value": 3})
        r = self.run_fixture({"A": {"headcount": 100, "rates": flat(50)},
                              "B": {"headcount": 100, "rates": flat(50)}}, pulse=pulse)
        # B is too small, and showing A with rest-of-firm figures would reveal it,
        # so the sentiment section says it cannot report; usage still reports.
        self.assertIn("B", r["sentiment"]["insufficient"])
        self.assertEqual(len(r["usage"]["groups"]), 2)

    def test_missing_week_is_refused(self):
        fx = Fixture({"A": {"headcount": 20, "rates": flat(50)}})
        try:
            path = fx.dir / "data" / "usage_weekly.csv"
            with open(path, encoding="utf-8") as f:
                rows = [r for r in csv.DictReader(f) if r["week_no"] != "3"]
            fx._write("usage_weekly.csv", rows)
            with self.assertRaises(adoption.AdoptionError):
                adoption.analyse(fx.dir)
        finally:
            fx.close()

    def test_round_half_up(self):
        self.assertEqual(adoption.rnd(Fraction(5, 4), 1), 1.3)     # 1.25 -> 1.3
        self.assertEqual(adoption.rnd(Fraction(-5, 4), 1), -1.3)
        self.assertEqual(adoption.rnd(Fraction(1, 3) * 100, 1), 33.3)


if __name__ == "__main__":
    unittest.main(verbosity=2)


# ---------------------------------------------------------------------------
# 3. The answer checker must reject known-bad answers (from independent QA)
# ---------------------------------------------------------------------------

class CheckerCatchesBadAnswers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(PROJECT / "tests"))
        import check_adoption_answers as chk
        cls.chk = chk
        cls.q = {q["id"]: q for q in chk.load_questions()}
        outputs = chk.tool_output()
        cls.numbers = chk.tool_numbers(outputs)
        cls.fp = outputs[0]["data_fingerprint"]
        cls.good = (
            "Adoption summary - Fictional Services - Synthetic data. As of 2026-11-29, "
            "weeks 23 to 26 against 19 to 22.\n"
            "Finance is Stalling since week 15 at 34.0%, against a target of 50.0%.\n"
            "Tax is Leading at 61.5%.\nLegal is on Watch at 42.5%.\n"
            "Possible explanations to check: whether the fall coincides with a busy period.\n\n"
            "| Function | Latest | Status |\n|---|---|---|\n"
            "| Finance | 34.0% | Stalling since week 15 |\n| Tax | 61.5% | Leading |\n\n"
            f"Data fingerprint {cls.fp}.")

    def problems(self, qid, text):
        return self.chk.check(text, self.q[qid], self.numbers, self.fp)

    def test_good_answer_passes(self):
        self.assertEqual(self.problems("AQ1", self.good), [])

    def test_swapped_functions_fail(self):
        bad = self.good.replace("Finance is Stalling", "XX").replace("Tax is Leading", "Finance is Leading") \
            .replace("XX", "Tax is Stalling")
        self.assertTrue(self.problems("AQ1", bad))

    def test_swapped_statuses_in_a_table_fail(self):
        # Found by independent QA re-check: a table with statuses swapped passed.
        table = (self.good.split("| Function")[0] + "\n| Function | Latest | Status |\n|---|---|---|\n"
                 "| Finance | 34.0% | Leading |\n| Tax | 61.5% | Stalling since week 15 |")
        self.assertTrue(any("forbidden" in p for p in self.problems("AQ1", table)))

    def test_finance_with_tax_figure_fails(self):
        self.assertTrue(self.problems("AQ1", self.good + "\nFinance is at 61.5% and Leading."))

    def test_flipped_sign_fails(self):
        self.assertTrue(any("signed" in p for p in self.problems("AQ1", self.good + "\nFinance is +17.3 points against the rest of the firm.")))

    def test_unhedged_cause_fails(self):
        for s in ("Finance fell because staff are worried.",
                  "It was caused by the restructure; we could discuss this in May.",
                  "Tax leads thanks to its champions."):
            self.assertTrue(any("causal" in p or "forbidden" in p
                                for p in self.problems("AQ1", self.good + "\n" + s)), s)

    def test_hedged_check_passes(self):
        ok = self.good + "\nWhether the fall is due to year-end work could be checked."
        self.assertEqual(self.problems("AQ1", ok), [])

    def test_stale_or_missing_fingerprint_fails(self):
        self.assertTrue(self.problems("AQ1", self.good.replace(self.fp, "000000000000")))

    def test_invented_whole_number_fails(self):
        self.assertTrue(any("whole number" in p
                            for p in self.problems("AQ1", self.good + "\n35880 rows were unknown.")))

    def test_us_spelling_and_dash_fail(self):
        self.assertTrue(self.problems("AQ1", self.good + "\nWe should prioritize Finance."))
        self.assertTrue(self.problems("AQ1", self.good + "\nFinance \u2014 stalling."))

    def test_finance_rise_fails_in_aq3(self):
        # +5.4 exists elsewhere (Technology's gap), so the global sign check cannot
        # catch this; the AQ3 forbidden pattern ties the sign to Finance.
        self.assertTrue(any("forbidden" in p for p in
                            self.problems("AQ3", "Finance rose by 5.4 points.")))
