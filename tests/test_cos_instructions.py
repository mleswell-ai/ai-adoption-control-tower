"""Chief of Staff v2 instruction files: word limits, no dashes, JSON shape, loadable."""
import json
import sys
import unittest
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

from core import runtime  # noqa: E402

PLAN = PROJECT_DIR / "agents" / "chief-of-staff" / "plan-instructions.md"
STEER = PROJECT_DIR / "agents" / "chief-of-staff" / "steer-instructions.md"
SHAPE = '{"choices": [{"menu_id": "M4", "slots": {"use_case": "UC-004"}, "reason": "..."}]}'


def words(path):
    return len(path.read_text(encoding="utf-8").split())


class CosInstructions(unittest.TestCase):
    def test_word_limits(self):
        self.assertLess(words(PLAN), 300)
        self.assertLess(words(STEER), 200)

    def test_no_dash_characters(self):
        for path in (PLAN, STEER):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn(chr(0x2014), text, path.name)      # em dash, written as a code
            self.assertNotIn(chr(0x2013), text, path.name)      # en dash

    def test_json_shape_line(self):
        self.assertIn(SHAPE, PLAN.read_text(encoding="utf-8"))
        self.assertIn("fewer", PLAN.read_text(encoding="utf-8").lower())

    def test_agents_load_with_config(self):
        config = json.loads((PROJECT_DIR / "data" / "config_v2.json").read_text(encoding="utf-8"))
        for name, path in (("chief_of_staff", PLAN), ("chief_of_staff_steer", STEER)):
            agent = runtime.load_agent(name, config, PROJECT_DIR)
            self.assertEqual(agent.name, name)
            self.assertEqual(agent.system_prompt, path.read_text(encoding="utf-8").strip())
            self.assertEqual(agent.max_steps, 1)


if __name__ == "__main__":
    unittest.main()
