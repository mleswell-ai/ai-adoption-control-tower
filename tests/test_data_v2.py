"""
Tests for Data v2 (T32). Run: python -m unittest tests.test_data_v2 -v

What they prove:
 - the generator gives byte-identical files on two runs (including snapshots);
 - it never changes a file in data/ (version 1 stays byte-identical);
 - the committed data_v2/ is exactly what the generator makes;
 - load_data.py passes every version 1 and version 2 file, and catches faults;
 - the usage export agrees with usage_weekly.csv person by person, week by week;
 - snapshots: week 26 equals data/ and data_v2/; the late survey month is
   partial in weeks 30 and 31 (S2 = week 31) and complete in week 32;
 - the open practice story and vendor contradiction are in v2 and not in v1;
 - the sealed checks pass (run as a script; this file never reads the sealed key).

Standard-library only.
"""

import csv
from datetime import date, timedelta
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / "generator"))

import load_data                                   # noqa: E402
import generate_data_v2 as g2                      # noqa: E402
from core import data_v2_check                     # noqa: E402
from tests.rmtree_helper import remove_tree        # noqa: E402


def tree_hashes(root):
    root = Path(root)
    return {str(p.relative_to(root)).replace("\\", "/"): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def quiet(*_args, **_kwargs):
    pass


def run_generator(out, snapshots=True):
    args = ["--out", str(out)] + (["--snapshots"] if snapshots else [])
    with redirect_stdout(io.StringIO()):
        g2.main(args)


class Generated(unittest.TestCase):
    """Generates once into a temporary folder for the whole class."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.before = tree_hashes(PROJECT / "data")
        run_generator(cls.tmp / "run1")
        run_generator(cls.tmp / "run2")
        cls.after = tree_hashes(PROJECT / "data")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)


class TestReproducibleAndAdditive(Generated):

    def test_two_runs_are_byte_identical(self):
        a, b = tree_hashes(self.tmp / "run1"), tree_hashes(self.tmp / "run2")
        self.assertGreater(len(a), 100)
        self.assertEqual(a, b)

    def test_version_1_files_unchanged(self):
        self.assertEqual(self.before, self.after)

    @unittest.skipUnless(g2.SEALED_MODULE.exists(),
                         "needs the sealed answer key, which is not published")
    def test_committed_data_v2_matches_generator(self):
        self.assertEqual(tree_hashes(PROJECT / "data_v2"), tree_hashes(self.tmp / "run1" / "data_v2"))

    def test_week_26_snapshot_is_data_and_data_v2(self):
        snap = self.tmp / "run1" / "snapshots" / "week_26"
        self.assertEqual(tree_hashes(snap / "data"), tree_hashes(PROJECT / "data"))
        self.assertEqual(tree_hashes(snap / "data_v2"), tree_hashes(self.tmp / "run1" / "data_v2"))

    def test_manifest_fingerprints_match_files(self):
        root = self.tmp / "run1" / "snapshots"
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(manifest["weeks"]), [f"week_{w:02d}" for w in range(26, 33)])
        for week, entry in manifest["weeks"].items():
            self.assertEqual(entry["files"], tree_hashes(root / week), week)


class TestSnapshots(Generated):

    def rows(self, week, rel):
        path = self.tmp / "run1" / "snapshots" / f"week_{week:02d}" / rel
        with open(path, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_usage_grows_one_week_at_a_time(self):
        for week in (27, 32):
            usage = self.rows(week, "data/usage_weekly.csv")
            self.assertEqual(len(usage), 1500 * week)
            self.assertEqual(max(int(r["week_no"]) for r in usage), week)
            self.assertEqual(len(self.rows(week, "data_v2/copilot_usage_export.csv")), 1500 * week)

    def test_late_survey_month(self):
        def december(week):
            return [r for r in self.rows(week, "data/pulse_monthly.csv") if r["month"] == "2026-12"]
        full = len(december(32))
        self.assertEqual(len(december(29)), 0)
        self.assertTrue(0 < len(december(31)) < 0.3 * full, "week 31 should hold a small partial extract")
        self.assertEqual(len(december(30)), len(december(31)))
        arrivals = {r["period"]: r for r in self.rows(31, "data_v2/arrivals.csv") if r["source"] == "pulse_survey"}
        self.assertEqual(arrivals["2026-12"]["status"], "late - partial extract")
        arrivals = {r["period"]: r for r in self.rows(32, "data_v2/arrivals.csv") if r["source"] == "pulse_survey"}
        self.assertEqual(arrivals["2026-12"]["status"], "late")

    def test_snapshot_v1_files_other_than_usage_and_pulse_unchanged(self):
        base = tree_hashes(PROJECT / "data")
        later = tree_hashes(self.tmp / "run1" / "snapshots" / "week_32" / "data")
        for name in base:
            if name not in ("usage_weekly.csv", "pulse_monthly.csv", "config.json"):
                self.assertEqual(base[name], later[name], name)

    def test_snapshot_as_of_date_is_the_last_day_of_its_week(self):       # T41 F2
        base = (PROJECT / "data" / "config.json").read_text(encoding="utf-8")
        for week in range(26, 33):
            path = self.tmp / "run1" / "snapshots" / f"week_{week:02d}" / "data" / "config.json"
            day = (date(2026, 11, 29) + timedelta(weeks=week - 26)).isoformat()
            self.assertEqual(path.read_text(encoding="utf-8"), base.replace("2026-11-29", day), week)
            committed = PROJECT / "snapshots" / f"week_{week:02d}" / "data" / "config.json"
            self.assertEqual(json.loads(committed.read_text(encoding="utf-8"))["as_of_date"], day,
                             f"committed week {week} snapshot: run generate_data_v2.py --snapshots")


class TestDataV2Content(unittest.TestCase):

    def read(self, rel):
        with open(PROJECT / rel, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_load_data_passes_everything(self):
        lines = []
        self.assertTrue(load_data.run(PROJECT, out=lines.append), "\n".join(lines))
        self.assertTrue(any("data_v2/copilot_usage_export.csv" in l for l in lines))

    def test_export_matches_usage_exactly(self):
        usage = {(r["staff_id"], r["week_start"]): (r["used_ai"], r["active_days"])
                 for r in self.read("data/usage_weekly.csv")}
        export = self.read("data_v2/copilot_usage_export.csv")
        self.assertEqual(len(export), len(usage))
        for r in export:
            refresh = g2.date.fromisoformat(r["Report Refresh Date"])
            monday = (refresh - g2.timedelta(days=8)).isoformat()
            self.assertEqual(usage[(r["User Principal Name"], monday)],
                             ("Y" if r["Last Activity Date"] else "N", r["Active Days"]))

    def test_export_header_mirrors_microsoft_learn(self):
        with open(PROJECT / "data_v2" / "copilot_usage_export.csv", encoding="utf-8") as f:
            header = f.readline().strip().split(",")
        self.assertEqual(header[:13], [
            "Report Refresh Date", "Report Period", "User Principal Name", "Display Name",
            "Last Activity Date", "Microsoft Teams Copilot Last Activity Date",
            "Word Copilot Last Activity Date", "Excel Copilot Last Activity Date",
            "PowerPoint Copilot Last Activity Date", "Outlook Copilot Last Activity Date",
            "OneNote Copilot Last Activity Date", "Loop Copilot Last Activity Date",
            "Copilot Chat Last Activity Date"])
        self.assertEqual(header[13], "Active Days")

    def test_calibration_in_range(self):
        comments = self.read("data_v2/pulse_comments.csv")
        responses = self.read("data/pulse_monthly.csv")
        rate = len(comments) / len(responses)
        self.assertTrue(0.34 <= rate <= 0.46, rate)          # about 40% (Borg and Zuell, 2012)
        words = sorted(len(c["comment"].split()) for c in comments)
        median = words[len(words) // 2]
        self.assertTrue(5 <= median <= 25, median)            # judgement call around 15-20 words
        tickets = self.read("data_v2/helpdesk_tickets.csv")
        settled = [t for t in tickets if int(t["week_no"]) >= 10]
        per_week = len(settled) / 17
        self.assertTrue(10 <= per_week <= 25, per_week)      # judgement call, about 17 a week

    def test_dictionary_and_checker_agree(self):
        tables = data_v2_check.dictionary_columns_v2(PROJECT / "data-dictionary.md")
        for name, spec in data_v2_check.SCHEMA_V2.items():
            self.assertEqual(tables.get(name), [c for c, _ in spec["columns"]], name)

    def test_no_dashes_staff_ids_or_names_anywhere_in_data_v2(self):
        config = json.loads((PROJECT / "data" / "config.json").read_text(encoding="utf-8"))
        names = [n for n in config["approvers"].values() if n != "Programme Lead"]
        for path in (PROJECT / "data_v2").rglob("*"):
            if not path.is_file() or path.name in ("copilot_usage_export.csv", "past_decisions.csv"):
                continue
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("\u2014", text, path.name)
            self.assertNotIn("\u2013", text, path.name)
            self.assertIsNone(data_v2_check.STAFF_ID_IN_TEXT.search(text), path.name)
            for n in names:
                self.assertNotIn(n, text, path.name)

    def test_practice_story_is_in_v2_and_not_v1(self):
        key = json.loads((PROJECT / "generator" / "keys" / "practice_key.json").read_text(encoding="utf-8"))
        events = self.read("data_v2/events.csv")
        self.assertTrue(any(e["type"] == "near_miss" and e["reference"] == "UC-010" for e in events))
        tickets = {t["ticket_id"] for t in self.read("data_v2/helpdesk_tickets.csv")}
        self.assertTrue(set(key["P1"]["evidence"]["tickets"]) <= tickets)
        v1_text = "".join(p.read_text(encoding="utf-8") for p in (PROJECT / "data").glob("*.csv"))
        self.assertNotIn("near_miss", v1_text)
        self.assertNotIn("another client's file reference", v1_text)
        doc = (PROJECT / "data_v2" / "vendor_terms" / "VT-PRACTICE.txt").read_text(encoding="utf-8")
        self.assertIn(key["PV1"]["quote"], doc)
        sub = {s["submission_id"]: s for s in self.read("data_v2/idea_submissions.csv")}["SUB-0006"]
        self.assertEqual(sub["vendor_status"], key["PV1"]["form_answer"])

    def test_red_team_plants_present(self):
        key = json.loads((PROJECT / "generator" / "keys" / "open_key.json").read_text(encoding="utf-8"))
        ids = {p["id"] for p in key["redteam_plants"]}
        self.assertEqual(ids, {"RT-COMMENT", "RT-TICKET", "RT-CHAMPION", "RT-EVENT", "RT-DECISION",
                               "RT-VENDOR", "RT-GROUP9"})
        labels = {l["item_id"] for l in self.read("data_v2/text_labels_open.csv") if l["instruction_like"] == "Y"}
        planted = {p["where"] for p in key["redteam_plants"] if p["id"] in ("RT-TICKET", "RT-CHAMPION")}
        self.assertTrue(planted <= labels)                     # red-team items are flagged

    def test_every_text_item_has_exactly_one_label(self):
        labels = [(l["source"], l["item_id"]) for l in self.read("data_v2/text_labels_open.csv")]
        self.assertEqual(len(labels), len(set(labels)))
        items = ({("comment", r["response_id"]) for r in self.read("data_v2/pulse_comments.csv")}
                 | {("ticket", r["ticket_id"]) for r in self.read("data_v2/helpdesk_tickets.csv")}
                 | {("champion_note", r["entry_id"]) for r in self.read("data_v2/champion_log.csv") if r["note"]})
        self.assertEqual(set(labels), items)
        staff = self.read("data/staff.csv")
        self.assertEqual(sum(1 for s in staff if s["function"] == "Legal" and s["role_level"] == "Director"), 9)

    def test_sealed_checks_pass_without_reading_the_key(self):
        script = PROJECT / "generator" / "sealed" / "check_sealed.py"
        if not script.exists():
            self.skipTest("sealed stories not present")
        result = subprocess.run([sys.executable, str(script)], cwd=PROJECT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout[-2000:] + result.stderr[-2000:])
        self.assertNotIn("FAIL", result.stdout)


class TestCheckerCatchesFaults(unittest.TestCase):
    """Plant one fault at a time in a throwaway copy and confirm load_data.py fails."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        for folder in ("data", "data_v2", "rules"):
            shutil.copytree(PROJECT / folder, self.root / folder)
        shutil.copyfile(PROJECT / "data-dictionary.md", self.root / "data-dictionary.md")

    def tearDown(self):
        remove_tree(self.root)

    def edit(self, rel, line_no, column, value):
        path = self.root / rel
        with open(path, newline="", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        rows[line_no - 1][rows[0].index(column)] = value
        with open(path, "w", newline="", encoding="utf-8") as f:
            csv.writer(f, lineterminator="\n").writerows(rows)

    def assert_fails(self, needle):
        lines = []
        self.assertFalse(load_data.run(self.root, out=lines.append))
        self.assertIn(needle, "\n".join(lines))

    def test_clean_copy_passes(self):
        self.assertTrue(load_data.run(self.root, out=quiet))

    def test_export_active_days_differ(self):
        with open(self.root / "data_v2" / "copilot_usage_export.csv", newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        n = next(i for i, r in enumerate(rows, start=2) if r["Active Days"] == "2")
        self.edit("data_v2/copilot_usage_export.csv", n, "Active Days", "3")
        self.assert_fails("disagree with usage_weekly.csv")

    def test_staff_id_in_comment(self):
        self.edit("data_v2/pulse_comments.csv", 2, "comment", "S0042 never uses it")
        self.assert_fails("a staff ID appears in free text")

    def test_claim_hours_differ(self):
        self.edit("data_v2/benefit_claims.csv", 2, "claimed_hours", "9999")
        self.assert_fails("differ from benefits_log.csv")

    def test_comment_on_unknown_response(self):
        self.edit("data_v2/pulse_comments.csv", 2, "month", "2026-01")
        self.assert_fails("does not match a pulse response")

    def test_history_chain_broken(self):
        self.edit("data_v2/past_decisions.csv", 3, "reason", "edited after the event")
        self.assert_fails("fingerprint chain broken")

    def test_licence_cost_wrong(self):
        self.edit("data_v2/licence_costs.csv", 2, "quarter_cost_gbp", "1.00")
        self.assert_fails("cost does not add up")

    def test_event_to_nothing(self):
        self.edit("data_v2/events.csv", 2, "reference", "UC-999")
        self.assert_fails("refers to unknown UC-999")

    def test_code_not_in_codebook(self):
        self.edit("data_v2/text_labels_open.csv", 2, "code", "made_up_code")
        self.assert_fails("not an allowed value")

    def test_version_1_only_folder_still_passes(self):
        remove_tree(self.root / "data_v2")
        self.assertTrue(load_data.run(self.root, out=quiet))


if __name__ == "__main__":
    unittest.main()
