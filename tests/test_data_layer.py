"""
Tests for the data layer (T08). Run from the project folder:

    python -m unittest tests.test_data_layer -v

Every test works on a temporary copy of the project, so the real data and
the real (append-only) Decision Log are never changed.
Standard-library Python only.
"""

import csv
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

import load_data                      # noqa: E402
from core import decision_log         # noqa: E402


def quiet(*_args, **_kwargs):
    pass


class Sandbox(unittest.TestCase):
    """Copies data/, data-dictionary.md and rules/ into a temporary folder."""

    def setUp(self):
        self.make_sandbox()

    def make_sandbox(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        shutil.copytree(PROJECT / "data", self.root / "data")
        shutil.copyfile(PROJECT / "data-dictionary.md", self.root / "data-dictionary.md")
        if (PROJECT / "rules").exists():
            shutil.copytree(PROJECT / "rules", self.root / "rules")
        self.log = self.root / "data" / "decision_log.csv"

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, **kw):
        base = dict(request="Prepare this week's steering pack", agent="Chief of Staff",
                    entry_type="Routing", human_decision="n/a", recommendation="Route R1",
                    path=self.log, project_dir=self.root, timestamp="2026-12-03T10:00:00Z")
        base.update(kw)
        return decision_log.append_entry(**base)

    def edit_cell(self, file_name, line, column, value):
        path = self.root / "data" / file_name
        with open(path, newline="", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        rows[line - 1][rows[0].index(column)] = value
        with open(path, "w", newline="", encoding="utf-8") as f:
            csv.writer(f, lineterminator="\n").writerows(rows)


class TestLoadData(Sandbox):

    def test_real_data_passes(self):
        self.assertTrue(load_data.run(self.root, out=quiet))

    def test_dictionary_and_checker_agree(self):
        tables = load_data.dictionary_columns(self.root / "data-dictionary.md")
        for name in load_data.SCHEMA:
            self.assertEqual(tables.get(name), load_data.column_names(name), name)

    def test_bad_values_are_caught(self):
        cases = [
            ("staff.csv", 2, "function", "Marketing"),          # not an allowed function
            ("usage_weekly.csv", 3, "active_days", "3"),        # used_ai is N on this line
            ("pulse_monthly.csv", 2, "worry", "6"),             # out of range
            ("capability_results.csv", 2, "passed", "Y"),       # score 66 is below the pass mark
            ("conditions.csv", 2, "due_date", "13/06/2026"),    # wrong date format
            ("risks.csv", 2, "use_case_id", "UC-999"),          # reference to nothing
            ("use_case_register.csv", 2, "route", "Partner nod"),
            ("use_case_backlog.csv", 2, "data_types", "internal; secret"),
        ]
        for file_name, line, column, value in cases:
            with self.subTest(file=file_name, column=column):
                self.tmp.cleanup()
                self.make_sandbox()                  # fresh copy for each case
                self.edit_cell(file_name, line, column, value)
                self.assertFalse(load_data.run(self.root, out=quiet))

    def test_more_bad_values_are_caught(self):
        cases = [
            ("staff.csv", 2, "staff_id", "S9999"),              # outside S0001 to S1500
            ("usage_weekly.csv", 2, "active_days", "\uff13"),   # full-width digit 3
            ("benefits_log.csv", 2, "period", "2026-00"),       # no month 00
            ("conditions.csv", 2, "due_date", "2026-02-30"),    # no 30 February
            ("capability_results.csv", 2, "function", "Tax"),   # S0001 is in Audit
        ]
        for file_name, line, column, value in cases:
            with self.subTest(file=file_name, column=column):
                self.tmp.cleanup()
                self.make_sandbox()
                self.edit_cell(file_name, line, column, value)
                self.assertFalse(load_data.run(self.root, out=quiet))

    def test_approval_rules(self):
        path = self.root / "data" / "approvals.csv"
        good = ["APR-0001", "2026-12-03T10:00:00Z", "A2", "UC-013", "use_case_register.csv",
                "Intake and Triage", "Data Protection Officer", "Alexis Brennan",
                "Approved", "", "2026-12-03T11:00:00Z", "DPIA covers this use"]
        bad = {
            "wrong role for A2": {6: "Finance lead", 7: "Priya Shah"},
            "name not the role's approver": {7: "Priya Shah"},
            "requester approves own item": {5: "Alexis Brennan"},
            "decided before created": {10: "2026-12-02T09:00:00Z"},
            "decided with no reason": {11: ""},
            "impossible time": {1: "2026-99-99T99:99:99Z"},
        }

        def write(row):
            header = path.read_text(encoding="utf-8").splitlines()[0]
            with open(path, "w", newline="", encoding="utf-8") as f:
                f.write(header + "\n")
                csv.writer(f, lineterminator="\n").writerow(row)

        write(good)
        self.assertTrue(load_data.run(self.root, out=quiet))
        for label, changes in bad.items():
            with self.subTest(label):
                row = list(good)
                for i, v in changes.items():
                    row[i] = v
                write(row)
                self.assertFalse(load_data.run(self.root, out=quiet))

    def test_excel_csv_utf8_file_is_accepted(self):
        path = self.root / "data" / "risks.csv"
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes().replace(b"\n", b"\r\n"))
        self.assertTrue(load_data.run(self.root, out=quiet))

    def test_non_utf8_file_fails_cleanly(self):
        path = self.root / "data" / "risks.csv"
        path.write_bytes(path.read_bytes().replace(b"Summaries", b"Summ\xe9ries"))
        output = []
        self.assertFalse(load_data.run(self.root, out=output.append))
        self.assertTrue(any("CSV UTF-8" in line for line in output))

    def test_missing_column_is_caught(self):
        path = self.root / "data" / "risks.csv"
        lines = path.read_text(encoding="utf-8").splitlines()
        lines[0] = lines[0].replace("impact", "severity")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertFalse(load_data.run(self.root, out=quiet))


@unittest.skipUnless((PROJECT / "rules" / "rules.json").exists(),
                     "rules/rules.json not created yet (T07)")
class TestWithT07Rules(Sandbox):
    """Checks that the register and T07's rules file agree."""

    def test_unknown_rule_id_is_caught(self):
        self.edit_cell("use_case_register.csv", 2, "rules_fired", "R1; ZZ99")
        self.assertFalse(load_data.run(self.root, out=quiet))

    def test_rule_ids_and_tiers_from_rules_are_accepted(self):
        _routes, tiers, rule_ids = load_data.from_rules(self.root / "rules" / "rules.json")
        tier = sorted(tiers - {"Green", "Amber", "Red"})[0] if tiers - {"Green", "Amber", "Red"} else "Red"
        self.edit_cell("use_case_register.csv", 2, "tier", tier)
        self.edit_cell("use_case_register.csv", 2, "rules_fired", "; ".join(sorted(rule_ids)[:2]))
        self.edit_cell("use_case_register.csv", 2, "status", "Rejected")
        # The tier and rule IDs are accepted. The only problem left is the T09
        # check that a rules-made entry has stored answers (this edit has none).
        output = []
        self.assertFalse(load_data.run(self.root, out=output.append))
        problems = [line.strip() for line in output if line.strip().startswith("- ")]
        self.assertEqual(problems, ["- UC-001: in the register but its confirmed answers are not stored"])

    @unittest.skipUnless((PROJECT / "core" / "triage.py").exists(), "core/triage.py not created yet (T07)")
    def test_triage_register_entries_fit_the_register(self):
        """Every register entry T07's apply_rules makes for the 18 new ideas
        must pass the register checks once T09 adds a use_case_id."""
        from core import triage
        rules = triage.load_rules()
        with open(self.root / "data" / "use_case_backlog.csv", newline="", encoding="utf-8") as f:
            ideas = list(csv.DictReader(f))[12:]
        # The backlog holds only some of the answers the rules need; T09's
        # intake conversation collects the rest. Fill the gaps twice: once
        # with "Unknown" (treated as the riskier answer) and once with the
        # first allowed value, so several tiers are exercised.
        path = self.root / "data" / "use_case_register.csv"
        with open(path, newline="", encoding="utf-8") as f:
            header = next(csv.reader(f))
        number, tiers_seen = 12, set()
        with open(path, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, lineterminator="\n")
            for fill in ("Unknown", "first"):
                for idea in ideas:
                    answers = dict(idea)
                    for name, spec in rules["inputs"].items():
                        if not answers.get(name):
                            answers[name] = "Unknown" if fill == "Unknown" else spec["allowed"][0]
                    entry = dict(triage.apply_rules(answers, rules)["register_entry"])
                    number += 1
                    entry["use_case_id"] = f"UC-{number:03d}"
                    tiers_seen.add(entry["tier"])
                    writer.writerow([entry.get(c, "") for c in header])
        self.assertGreater(len(tiers_seen), 1)

        # T09 resolved the gap found here in T08: a Not permitted idea has no
        # review date (decision T09-D4). These rows are written directly,
        # without the intake step, so the only problem allowed is T09's check
        # that their confirmed answers are not stored.
        output = []
        shown, load_data.MAX_SHOWN = load_data.MAX_SHOWN, 10_000   # list every problem
        try:
            load_data.run(self.root, out=output.append)
        finally:
            load_data.MAX_SHOWN = shown
        problems = [line.strip() for line in output if line.strip().startswith("- ")]
        unexpected = []
        for line in problems:
            if line.endswith("in the register but its confirmed answers are not stored"):
                continue
            unexpected.append(line)
        self.assertEqual(unexpected, [], "\n".join(output))


class TestDecisionLog(Sandbox):

    def test_round_trip(self):
        written = self.add()
        self.assertEqual(written["log_id"], "LOG-000001")
        self.assertEqual(decision_log.find_entry("LOG-000001", self.log), written)
        self.assertTrue(decision_log.verify_chain(self.log)[0])
        self.assertTrue(load_data.run(self.root, out=quiet))

    def test_chain_links_rows(self):
        first = self.add()
        second = self.add(entry_type="Recommendation", human_decision="Pending",
                          agent="Intake and Triage", item_ref="UC-013",
                          recommendation="Red tier: DPO sign-off needed")
        self.assertEqual(second["prev_hash"], first["row_hash"])

    def test_edit_is_detected(self):
        self.add()
        self.add(entry_type="Decision", human_decision="Approved", item_ref="APR-0001",
                 agent="tower decide", approver="Priya Shah",
                 reason="Conditions agreed with the Finance team")
        text = self.log.read_text(encoding="utf-8").replace("Priya Shah", "Someone Else")
        self.log.write_text(text, encoding="utf-8")
        ok, message = decision_log.verify_chain(self.log)
        self.assertFalse(ok)
        self.assertIn("LOG-000002", message)
        with self.assertRaises(decision_log.LogError):
            self.add()                               # refuses to write to a tampered log

    def test_deleted_row_is_detected(self):
        for _ in range(3):
            self.add()
        lines = self.log.read_text(encoding="utf-8").splitlines()
        del lines[2]                                 # remove LOG-000002
        self.log.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertFalse(decision_log.verify_chain(self.log)[0])

    def test_rules_refuse_bad_rows(self):
        decide = dict(entry_type="Decision", human_decision="Approved", item_ref="APR-0001",
                      agent="tower decide", approver="Priya Shah", reason="Agreed with Finance")
        bad = [
            dict(decide, approver=""),                              # no approver
            dict(decide, reason=""),                                # no reason
            dict(decide, human_decision="Pending"),                 # wrong decision value
            dict(decide, agent="Intake and Triage"),                # an agent recording a decision
            dict(decide, approver="Chief of Staff"),                # an agent as the approver
            dict(decide, approver="Mickey Mouse"),                  # not a named approver
            dict(decide, item_ref="banana"),                        # not an approval ID
            dict(entry_type="Routing", human_decision="Approved"),  # agents cannot approve
            dict(approver="Priya Shah"),                            # approver on a routing row
            dict(agent="Rogue agent"),                              # unknown writer
            dict(entry_type="Correction", item_ref="LOG-000099", reason="typo"),
            dict(timestamp="3 Dec 2026"),
            dict(timestamp="2026-99-99T99:99:99Z"),                 # right shape, not a real time
        ]
        for kw in bad:
            with self.subTest(**{k: v for k, v in kw.items() if k != "path"}):
                with self.assertRaises(decision_log.LogError):
                    self.add(**kw)
        self.assertEqual(decision_log.read_log(self.log), [])   # nothing was written

    def test_correction_points_back(self):
        self.add()
        fix = self.add(entry_type="Correction", item_ref="LOG-000001",
                       reason="Request text was recorded against the wrong week")
        self.assertEqual(fix["log_id"], "LOG-000002")

    def test_formula_text_is_neutralised(self):
        row = self.add(request="=HYPERLINK(\"http://example.invalid\")")
        self.assertTrue(row["request"].startswith("'="))
        row = self.add(request="＝SUM(A1)")
        self.assertTrue(row["request"].startswith("'"))

    def test_a_person_can_record_a_decision(self):
        row = self.add(entry_type="Decision", human_decision="Approved", item_ref="APR-0001",
                       agent="tower decide", approver="Priya Shah", reason="Agreed with Finance")
        self.assertEqual(row["approver"], "Priya Shah")
        self.assertTrue(load_data.run(self.root, out=quiet))

    def test_very_long_text_is_capped_and_log_stays_readable(self):
        row = self.add(request="x" * 200_000)
        self.assertLessEqual(len(row["request"]), decision_log.MAX_TEXT)
        self.add()                                   # the log can still be written
        self.assertTrue(decision_log.verify_chain(self.log)[0])

    def test_extra_column_is_detected(self):
        self.add()
        lines = self.log.read_text(encoding="utf-8").splitlines()
        lines[1] += ",extra"
        self.log.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertFalse(decision_log.verify_chain(self.log)[0])

    def test_log_verify_reports_latest_fingerprint(self):
        row = self.add()
        ok, message = decision_log.verify_chain(self.log)
        self.assertTrue(ok)
        self.assertIn(row["row_hash"], message)

    def test_multiline_text_becomes_one_line(self):
        row = self.add(request="line one\nline two\r\n  line three")
        self.assertEqual(row["request"], "line one line two line three")


if __name__ == "__main__":
    unittest.main()
