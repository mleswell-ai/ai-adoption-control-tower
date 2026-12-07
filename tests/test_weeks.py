"""
Weeks 26 to 29 in sequence, with no model (T41 findings F2 and F8).

    python -m unittest tests.test_weeks -v

One throwaway project copy; each later week is laid over it from snapshots/ exactly as the T41 week
driver does (tests/t41_weeks.overlay). Each week must pass the data check on every file, move the
"as of" date on by 7 days, count weeks up to N, give the page and the Investigator tools the same
weeks, and keep the Value and Risks cards. Synthetic data only. Standard-library Python only.
"""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

import load_data                                             # noqa: E402
from core import adoption as adoption_mod, pack, pack_run, pack_v2   # noqa: E402
from tests.t37_helpers import make_project, remove_project   # noqa: E402
from tests.t41_weeks import overlay                          # noqa: E402
from tools import investigator                               # noqa: E402


class TestWeeks26To29(unittest.TestCase):
    def test_each_week_loads_moves_on_and_keeps_its_cards(self):
        root = make_project(prefix="ct_weeks_")
        self.addCleanup(remove_project, root)
        fingerprint = (root / "data" / "config_v2.json").read_bytes()
        for week in range(26, 30):
            with self.subTest(week=week):
                if week > 26:
                    self.assertIn("data/config.json", overlay(root, week))
                self.assertEqual((root / "data" / "config_v2.json").read_bytes(), fingerprint)
                lines = []
                self.assertTrue(load_data.run(root, out=lines.append), "\n".join(lines))
                self.assertEqual(lines[-1].strip(), "28 of 28 files PASS")

                as_of = (date(2026, 11, 29) + timedelta(weeks=week - 26)).isoformat()
                base = pack_run._base_run_nolog(root)
                page = pack.render(base, {"Run": "", "Steer": "", "Intervention summary": ""},
                                   {"needed": [], "also_pending": []}, "")
                self.assertTrue(page.startswith(f"# Steering pack (DRAFT) - week to {as_of}\n"), page[:80])
                adoption = base["sections"]["adoption"]["data"]
                self.assertEqual(adoption_mod.analyse(project_dir=root)["usage"]["weeks_available"],
                                 f"1 to {week}")
                self.assertEqual(adoption["latest_block"]["weeks"], f"{week - 3} to {week}")

                sections = pack_v2._v1_sections(base)
                for name in ("Adoption", "Value", "Risks and overdue conditions"):
                    self.assertTrue(sections[name], name)
                    self.assertNotIn(pack.NOT_AVAILABLE, "\n".join(sections[name]), name)
                self.assertIn("Verified net hours: 3,903", "\n".join(sections["Value"]))

                data, led = investigator.Data(root), investigator.Ledger()
                self.assertEqual(data.as_of.isoformat(), as_of)
                self.assertEqual(data.latest_week, week)
                investigator.adoption_summary(data, led, "c1")
                self.assertEqual({f["period"] for f in led.facts.values()
                                  if f["measure"] == "weekly active rate"}, {f"weeks {week - 3} to {week}"})
                finance = next(g for g in adoption["groups"] if g["group"] == "Finance")
                self.assertIn(finance["latest_rate_pct"],
                              [f["value"] for f in led.facts.values()
                               if f["measure"] == "weekly active rate" and f["group"] == "Finance"])


if __name__ == "__main__":
    unittest.main()
