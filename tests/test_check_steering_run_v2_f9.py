"""T41 F9: checker V2 (base figures) and V11 (nobody approved anything in this run) fit any data set
and a continuous run. Standard library only; no model is called."""

import sys
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from core import pack_run, pack_v2                                        # noqa: E402
from tests import check_steering_run_v2 as checker                        # noqa: E402
from tests.t37_helpers import make_project, remove_project                # noqa: E402


class TestV2FromTheProjectsOwnData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = make_project("ct_f9_base_")
        cls.other = make_project("ct_f9_other_")
        path = cls.other / "data" / "conditions.csv"                      # a different data set: C-007 due earlier
        text = path.read_text(encoding="utf-8")
        assert "2026-10-31,Open" in text
        path.write_text(text.replace("2026-10-31,Open", "2026-10-01,Open", 1), encoding="utf-8")
        cls.base_lines = checker.base_lines(cls.base, pack_run, pack_v2)
        cls.other_lines = checker.base_lines(cls.other, pack_run, pack_v2)

    @classmethod
    def tearDownClass(cls):
        remove_project(cls.base)
        remove_project(cls.other)

    def test_the_two_data_sets_give_different_base_lines(self):
        self.assertNotEqual(self.base_lines, self.other_lines)

    def test_a_correct_page_for_the_other_data_set_passes(self):
        page = "# Pack\n\n" + "\n".join(self.other_lines) + "\n"
        self.assertEqual(checker.missing_base(page, self.other_lines), [])

    def test_the_base_pages_figures_fail_on_the_other_data_set(self):
        page = "# Pack\n\n" + "\n".join(self.base_lines) + "\n"
        self.assertNotEqual(checker.missing_base(page, self.other_lines), [])

    def test_v2_still_fails_when_a_base_figure_is_removed(self):
        page = "\n".join(self.other_lines)
        dropped = self.other_lines[0]
        page = page.replace(dropped, "")
        self.assertIn(dropped[:60], checker.missing_base(page, self.other_lines))

    def test_a_card_that_is_not_available_fails(self):
        lines = [checker.NOT_AVAILABLE + ": Value"]
        self.assertNotEqual(checker.missing_base("\n".join(lines), lines), [])


def row(**kw):
    return kw


class TestV11ThisRunOnly(unittest.TestCase):
    RUN = "RUN-new"
    EARLIER = "2026-12-01T10:00:00Z"
    START = "2026-12-08T09:00:00Z"
    LATER = "2026-12-08T09:05:00Z"

    def log(self, *extra):
        return [row(log_id="L1", entry_type="Decision", item_ref="RUN-old", timestamp=self.EARLIER),
                row(log_id="L2", entry_type="Recommendation", item_ref=self.RUN, timestamp=self.START)] + list(extra)

    def approvals(self, *extra):
        return [row(approval_id="APR-1", created=self.EARLIER, item_ref="RUN-old", status="Approved",
                    decided_at=self.EARLIER),
                row(approval_id="APR-2", created=self.START, item_ref=self.RUN, status="Pending",
                    decided_at="")] + list(extra)

    def start(self, log, approvals):
        return checker.run_start(log, approvals, self.RUN)

    def test_the_start_is_the_runs_first_log_row(self):
        self.assertEqual(self.start(self.log(), self.approvals()), self.START)

    def test_earlier_approvals_do_not_fail_the_run(self):
        log, apr = self.log(), self.approvals()
        self.assertEqual(checker.approved_in_run(log, apr, self.start(log, apr)), [])

    def test_a_decision_row_in_this_run_fails(self):
        log = self.log(row(log_id="L3", entry_type="Decision", item_ref=self.RUN, timestamp=self.LATER))
        apr = self.approvals()
        self.assertEqual(checker.approved_in_run(log, apr, self.start(log, apr)), ["Decision row L3"])

    def test_an_approval_decided_in_this_run_fails(self):
        log = self.log()
        apr = self.approvals(row(approval_id="APR-3", created=self.EARLIER, item_ref="RUN-old",
                                 status="Approved", decided_at=self.LATER))
        self.assertEqual(checker.approved_in_run(log, apr, self.start(log, apr)),
                         ["approval APR-3 is Approved"])

    def test_a_new_approval_that_is_not_pending_fails(self):
        log = self.log()
        apr = self.approvals(row(approval_id="APR-4", created=self.LATER, item_ref=self.RUN,
                                 status="Rejected", decided_at=""))
        self.assertEqual(checker.approved_in_run(log, apr, self.start(log, apr)),
                         ["approval APR-4 is Rejected"])

    def test_a_fresh_project_keeps_the_original_rule(self):
        self.assertEqual(checker.approved_in_run([], [row(approval_id="APR-9", created="", status="Approved",
                                                          decided_at="")], ""), ["approval APR-9 is Approved"])
        self.assertEqual(checker.approved_in_run([], [], ""), [])


if __name__ == "__main__":
    unittest.main()
