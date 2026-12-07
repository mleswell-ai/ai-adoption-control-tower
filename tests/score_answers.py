"""
score_answers.py - scores written answers against the 4 known-answer
questions in tests/value_risk_questions.csv (T12).

Usage:
    python tests/score_answers.py ANSWERS.md [ANSWERS2.md ...]

For each file and question: every must_mention term must appear, and no
must_not_mention term may appear. Thousands separators are ignored, so
"3,903" matches "3903". The whole file is searched, so this checks that the
facts are present and the forbidden figures absent, not which answer they
sit under. Exit code 0 = all PASS. Standard-library Python only.
"""

import csv
import re
import sys
from pathlib import Path

QUESTIONS = Path(__file__).resolve().parent / "value_risk_questions.csv"


def load_questions(path=QUESTIONS):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def score(text, questions):
    """Return [(question id, problems)] for one answers text."""
    norm = re.sub(r"(?<=\d),(?=\d{3})", "", text).lower()
    results = []
    for q in questions:
        must = [m for m in q["must_mention"].split(";") if m]
        never = [m for m in q["must_not_mention"].split(";") if m]
        problems = [f"missing '{m}'" for m in must if m.lower() not in norm]
        problems += [f"contains '{m}'" for m in never if m.lower() in norm]
        results.append((q["id"], problems))
    return results


def main(paths):
    if not paths:
        print(__doc__)
        return 2
    questions, failed = load_questions(), 0
    for p in paths:
        for qid, problems in score(Path(p).read_text(encoding="utf-8"), questions):
            failed += bool(problems)
            print(f"{'FAIL' if problems else 'PASS'}  {Path(p).name}  {qid}"
                  + (f"  {'; '.join(problems)}" if problems else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
