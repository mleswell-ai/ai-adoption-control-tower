"""Tests for core/flags.py (T37 contract section 5.1). Standard library only."""

import csv
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import flags as F  # noqa: E402
from tools.investigator import MEASURES  # noqa: E402


def _clear_readonly(func, path, exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _csv_column(rel, column):
    with (ROOT / rel).open(encoding="utf-8-sig", newline="") as f:
        return [r[column] for r in csv.DictReader(f)]


def _base():
    """A hand-built flags dict with every function status that matters."""
    return {"week": 26,
            "functions": [{"function": "Finance", "status": "Stalling"},
                          {"function": "Legal", "status": "Watch"},
                          {"function": "Tax", "status": "Leading"},
                          {"function": "Audit", "status": "Below target"},
                          {"function": "Technology", "status": "On target"}],
            "sentiment_shifts": [], "capability_gaps": [], "unverified_claims": [],
            "new_claims": [], "overdue_conditions": [], "risks": [], "events": []}


def _ids(items):
    return [(i["menu_id"], tuple(sorted(i["slots"].items()))) for i in items]


class RealWeek26(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.flags = F.build_flags(ROOT)
        cls.items = F.eligible_items(cls.flags, project_dir=ROOT)

    def test_week_and_target(self):
        self.assertEqual(self.flags["week"], 26)
        self.assertEqual(self.flags["as_of"], "2026-11-29")
        self.assertEqual(self.flags["adoption_target"], 50)
        self.assertEqual(self.flags["not_available"], [])

    def test_all_eight_functions(self):
        self.assertEqual(len(self.flags["functions"]), 8)
        for f in self.flags["functions"]:
            self.assertEqual(set(f), {"function", "status", "latest_rate_pct", "points_below_target"})

    def test_finance_is_top_issue(self):
        top = self.flags["top_issue"]
        self.assertEqual((top["function"], top["status"], top["points_below_target"]),
                         ("Finance", "Stalling", 16.0))
        self.assertTrue(top["rule"])

    def test_tax_leading(self):
        tax = next(f for f in self.flags["functions"] if f["function"] == "Tax")
        self.assertEqual(tax["status"], "Leading")

    def test_uc004_unverified(self):
        uc = [u for u in self.flags["unverified_claims"] if u["use_case"] == "UC-004"]
        self.assertEqual(len(uc), 1)
        self.assertEqual(uc[0]["claimed_hours"], 412)

    def test_overdue_conditions(self):
        ids = {c["condition_id"] for c in self.flags["overdue_conditions"]}
        self.assertEqual(ids, {"C-007", "C-015"})

    def test_sentiment_measures_are_on_the_menu_list(self):
        self.assertTrue(self.flags["sentiment_shifts"])
        for s in self.flags["sentiment_shifts"]:
            self.assertIn(s["measure"], MEASURES)

    def test_event_is_vendor_notice_for_registered_use_case(self):
        self.assertEqual([(e["event_id"], e["type"]) for e in self.flags["events"]],
                         [("EV-0028", "vendor_notice")])

    def test_every_eligible_slot_value_appears_in_flags(self):
        text = json.dumps(self.flags)
        self.assertTrue(self.items)
        for item in self.items:
            for value in item["slots"].values():
                self.assertIn(json.dumps(value), text, f"{item['menu_id']} {value}")

    def test_eligible_in_menu_order_without_duplicates(self):
        order = [i["menu_id"] for i in self.items]
        self.assertEqual(order, sorted(order))
        self.assertEqual(len(_ids(self.items)), len(set(_ids(self.items))))
        for i in self.items:
            self.assertTrue(i["question"])
        self.assertEqual(_ids(self.items)[0], ("M1", (("function", "Finance"),)))

    def test_no_free_text_in_flags(self):
        blob = json.dumps(self.flags)
        canaries = (_csv_column("data_v2/events.csv", "summary")
                    + _csv_column("data/risks.csv", "description")
                    + _csv_column("data/use_case_register.csv", "title")
                    + _csv_column("data/conditions.csv", "condition"))
        canaries = [c for c in canaries if len(c) > 15]
        self.assertTrue(canaries)
        for c in canaries:
            self.assertNotIn(c, blob)
        self.assertNotIn("summary", self.flags["events"][0])
        for k in ("comment", "description", "note", "title", "condition"):
            self.assertNotIn(f'"{k}"', blob)

    def test_no_staff_id_pattern(self):
        self.assertIsNone(re.search(r"\bS\d{4}\b", json.dumps(self.flags)))
        self.assertIsNone(re.search(r"\bS\d{4}\b", json.dumps(self.items)))

    def test_same_input_twice_is_identical(self):
        self.assertEqual(F.build_flags(ROOT), F.build_flags(ROOT))
        self.assertEqual(F.eligible_items(self.flags, project_dir=ROOT), self.items)


class MissingSource(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="t37flags_"))
        for name in ("data", "data_v2"):
            shutil.copytree(ROOT / name, self.tmp / name)

    def tearDown(self):
        kw = {"onexc": _clear_readonly} if sys.version_info >= (3, 12) else {"onerror": _clear_readonly}
        shutil.rmtree(self.tmp, **kw)

    def test_missing_events_file_is_not_available(self):
        (self.tmp / "data_v2" / "events.csv").unlink()
        flags = F.build_flags(self.tmp)
        self.assertEqual(flags["events"], [])
        self.assertEqual([n["source"] for n in flags["not_available"]], ["events"])
        self.assertEqual(flags["top_issue"]["function"], "Finance")

    def test_missing_benefit_claims_is_not_available(self):
        (self.tmp / "data_v2" / "benefit_claims.csv").unlink()
        flags = F.build_flags(self.tmp)
        self.assertEqual(flags["new_claims"], [])
        self.assertIn("benefit claims", [n["source"] for n in flags["not_available"]])
        self.assertTrue(flags["overdue_conditions"])

    def test_missing_usage_export_gives_empty_flags_not_exception(self):
        (self.tmp / "data_v2" / "copilot_usage_export.csv").unlink()
        flags = F.build_flags(self.tmp)
        self.assertIsNone(flags["top_issue"])
        self.assertEqual(flags["functions"], [])
        self.assertTrue(flags["not_available"])
        items = F.eligible_items(flags, project_dir=ROOT, data_root=self.tmp)
        self.assertFalse([i for i in items if i["menu_id"] in ("M1", "M2", "M3", "M6")])


class Eligibility(unittest.TestCase):
    def items(self, flags):
        return _ids(F.eligible_items(flags, project_dir=ROOT))

    def test_m1_stalling_and_watch_only(self):
        got = [i for i in self.items(_base()) if i[0] == "M1"]
        self.assertEqual(got, [("M1", (("function", "Finance"),)), ("M1", (("function", "Legal"),))])

    def test_m2_each_shift(self):
        f = _base()
        f["sentiment_shifts"] = [{"function": "Finance", "measure": "worry"},
                                 {"function": "Tax", "measure": "confidence"}]
        got = [i for i in self.items(f) if i[0] == "M2"]
        self.assertEqual(got, [("M2", (("function", "Finance"), ("measure", "worry"))),
                               ("M2", (("function", "Tax"), ("measure", "confidence")))])

    def test_m2_unknown_measure_is_left_out(self):
        f = _base()
        f["sentiment_shifts"] = [{"function": "Finance", "measure": "mood"}]
        self.assertEqual([i for i in self.items(f) if i[0] == "M2"], [])

    def test_m3_each_gap(self):
        f = _base()
        f["capability_gaps"] = [{"function": "Audit", "gap_to_rest_points": -12.0}]
        self.assertEqual([i for i in self.items(f) if i[0] == "M3"],
                         [("M3", (("function", "Audit"),))])

    def test_m4_unverified_and_new_claims_deduplicated(self):
        f = _base()
        f["unverified_claims"] = [{"use_case": "UC-004", "function": "Legal", "claimed_hours": 412}]
        f["new_claims"] = [{"use_case": "UC-004", "benefit_id": "B-020"},
                           {"use_case": "UC-002", "benefit_id": "B-010"}]
        self.assertEqual([i for i in self.items(f) if i[0] == "M4"],
                         [("M4", (("use_case", "UC-004"),)), ("M4", (("use_case", "UC-002"),))])

    def test_m5_use_cases_then_functions(self):
        f = _base()
        f["overdue_conditions"] = [{"condition_id": "C-007", "use_case": "UC-004",
                                    "function": "Legal", "days_overdue": 29}]
        f["risks"] = [{"risk_id": "R-001", "use_case": "UC-004", "function": "Legal", "score": 15}]
        f["events"] = [{"event_id": "EV-0028", "type": "vendor_notice", "use_case": "UC-012"}]
        self.assertEqual([i for i in self.items(f) if i[0] == "M5"],
                         [("M5", (("use_case", "UC-004"),)), ("M5", (("use_case", "UC-012"),)),
                          ("M5", (("function", "Legal"),))])

    def test_m6_leading_only(self):
        self.assertEqual([i for i in self.items(_base()) if i[0] == "M6"],
                         [("M6", (("function", "Tax"),))])

    def test_nothing_flagged_gives_nothing(self):
        f = _base()
        f["functions"] = [{"function": "Audit", "status": "Below target"}]
        self.assertEqual(self.items(f), [])

    def test_refused_pair_is_left_out(self):
        f = _base()
        f["unverified_claims"] = [{"use_case": "UC-999", "function": "Legal", "claimed_hours": 1}]
        self.assertEqual([i for i in self.items(f) if i[0] == "M4"], [])


if __name__ == "__main__":
    unittest.main()
