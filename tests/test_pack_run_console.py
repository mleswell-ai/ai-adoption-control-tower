"""QA round 1 fix: the console 'unmatched' count comes from the record's provenance problem, not a constant."""
import json
import sys
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
from core import pack_run  # noqa: E402

FIXTURE = PROJECT / "tests" / "fixtures" / "t37_run1" / "pack_run.json"


def _pack_line(record):
    return next(x for x in pack_run.summary_lines(record) if x.startswith("Pack built:"))


class ConsoleUnmatchedTest(unittest.TestCase):
    def setUp(self):
        self.record = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_clean_record_shows_zero_unmatched(self):
        self.record["problems"] = []
        self.assertIn(", 0 unmatched", _pack_line(self.record))

    def test_unmatched_figures_are_counted(self):
        self.record["problems"] = ["figures not found in the evidence (provenance check): 7777, 12.5"]
        self.assertIn(", 2 unmatched", _pack_line(self.record))


if __name__ == "__main__":
    unittest.main()
