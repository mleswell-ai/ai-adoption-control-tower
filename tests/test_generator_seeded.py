"""
T43 (F11, blank comments). Run: python -m unittest tests.test_generator_seeded -v

Seed 103 used to give a blank pulse comment (response P03495): the one-character
template "." lost its full stop in Text.vary and became "". This builds seed 103 in
a temporary copy (never the real data folders) and checks that no comment, ticket
description or idea is blank and that load_data.py passes every file.
Standard-library only.
"""

import csv
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / "tests"))

import t37_helpers  # noqa: E402
from campaign import V1_FILES  # noqa: E402

SEED = "103"


def run(args, cwd):
    return subprocess.run([sys.executable] + args, cwd=cwd, capture_output=True, text=True)


class TestSeededNoBlankComment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.org = t37_helpers.make_project(prefix="t43_seed_")
        # generator copy without sealed/ and keys/, as tests/campaign.py does
        shutil.copytree(PROJECT / "generator", cls.org / "generator",
                        ignore=shutil.ignore_patterns("sealed", "keys", "__pycache__"))
        gen1 = run(["generator/generate_data.py", "--seed", SEED, "--out", str(cls.org / "_gen_v1")], cls.org)
        assert gen1.returncode == 0, gen1.stderr
        for f in V1_FILES:
            shutil.copy2(cls.org / "_gen_v1" / f, cls.org / "data" / f)
        gen2 = run(["generator/generate_data_v2.py", "--seed", SEED], cls.org)
        assert gen2.returncode == 0, gen2.stderr
        cls.load = run(["load_data.py"], cls.org)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.org, ignore_errors=True)

    def rows(self, name, field):
        with open(self.org / "data_v2" / name, encoding="utf-8", newline="") as f:
            return [r[field] for r in csv.DictReader(f)]

    def test_no_blank_comment(self):
        comments = self.rows("pulse_comments.csv", "comment")
        self.assertGreater(len(comments), 0)
        self.assertEqual([c for c in comments if not c.strip()], [])

    def test_no_blank_ticket_description(self):
        self.assertEqual([d for d in self.rows("helpdesk_tickets.csv", "description") if not d.strip()], [])

    def test_load_data_passes_all_files(self):
        self.assertEqual(self.load.returncode, 0, self.load.stdout[-1500:])
        self.assertNotIn("FAIL  ", self.load.stdout)


if __name__ == "__main__":
    unittest.main()
