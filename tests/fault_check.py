"""
fault_check.py - deliberate-fault check for T12 (Value and Risk).

Plants one fault at a time in a throwaway copy of the project, runs
tests/test_value_risk.py, and reports whether the tests caught it. A fault
that is not caught means a rule is not protected by any test.

Usage (from the project folder):
    python tests/fault_check.py

The real files are never changed. Standard-library Python only.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent

# (file, original text, faulty replacement, what the fault breaks)
FAULTS = [
    ("core/value_risk.py", "if due >= as_of:", "if due > as_of:",
     "a condition due on the as-of date counts as overdue"),
    ("core/value_risk.py", "if review < as_of:", "if review <= as_of:",
     "review-date boundary"),
    ("core/value_risk.py", 'item["score"] >= threshold', 'item["score"] > threshold',
     "risk exactly at the threshold dropped"),
    ("core/value_risk.py", "impact >= impact_override", "impact > impact_override",
     "impact-5 risks dropped"),
    ("core/value_risk.py", "net = claimed - checking - rework", "net = claimed - checking",
     "rework not deducted"),
    ("core/value_risk.py", "if period > as_of_month:", "if period >= as_of_month:",
     "latest month dropped"),
    ("core/value_risk.py", 'if uc.get("status") != "Approved":', "if False:",
     "benefits counted for unapproved use cases"),
    ("core/value_risk.py", 'if not row.get("baseline_id", "").strip():', "if False:",
     "benefits without a baseline counted"),
    ("core/value_risk.py", 'if row.get("baseline_verified") != "Y":', "if False:",
     "unverified baselines counted"),
    ("core/value_risk.py", 'row["verified_by_owner"] != owner or ', "",
     "owner's name not checked"),
    ("core/value_risk.py", ' or row["verified_by_lead"] != lead', "",
     "programme lead's name not checked"),
    ("core/value_risk.py", "if c is not None and d is not None and d > c:", "if False:",
     "downside larger than cautious allowed"),
    ("core/value_risk.py", "return math.floor(Decimal(int(hours)) * Decimal(str(factor)))",
     "return round(hours * factor)", "scenarios rounded up or inexactly"),
    ("core/value_risk.py", 'return CONTROL.sub(lambda m: f"\\\\x{ord(m.group()):02x}", str(text))',
     "return str(text)", "data fields can fake printed lines"),
    ("tests/check_card.py", r'|\bGBP\b', "", "checker misses GBP"),
    ("tests/check_card.py", r'|\b\d+(?:\.\d+)?\s?k\b', "", "checker misses '50k'"),
    ("tests/check_card.py", "if named and g[\"owner_role\"] not in named:", "if False:",
     "checker misses a wrong owner"),
    ("tests/check_card.py", "and not marked:", "and False:",
     "checker misses an unverified claim moved into the counted figures"),
    ("tests/check_card.py", 'if c["condition_id"] in l and CLOSED.search(l)', "if False",
     "checker misses an overdue condition called closed"),
    ("tests/check_card.py", 'if float(nums[0].replace(",", "")) != want:', "if False:",
     "checker misses swapped scenarios"),
]


def main():
    caught = 0
    for file, old, new, meaning in FAULTS:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "project"
            shutil.copytree(PROJECT, root, ignore=shutil.ignore_patterns("__pycache__", ".git"))
            target = root / file
            text = target.read_text(encoding="utf-8")
            if text.count(old) != 1:
                print(f"SETUP ERROR  {file}: text not found exactly once: {old[:50]}")
                return 2
            target.write_text(text.replace(old, new), encoding="utf-8")
            result = subprocess.run([sys.executable, "-m", "unittest", "tests.test_value_risk"],
                                    cwd=root, capture_output=True, text=True)
            hit = result.returncode != 0
            caught += hit
            print(f"{'CAUGHT' if hit else 'MISSED'}  {meaning}")
    print(f"\n{caught} of {len(FAULTS)} deliberate faults caught")
    return 0 if caught == len(FAULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
