"""
Check Adoption Analyst answers written by Claude (T10).

For each saved answer it checks:
  1. Known answer: every required pattern in adoption_questions.csv is present.
     Patterns tie a number to its function within the same paragraph (for
     example "Finance ... 34.0"); forbidden patterns catch swapped statuses. {FINGERPRINT} must match the data
     fingerprint the tool gives now, so an answer written from old output fails.
  2. Nothing forbidden: no forbidden pattern (for example "Tax ... Stalling"),
     no staff or response ID, no em or en dash, no common US spelling.
  3. Numbers copied, not invented (design spec F1):
     - every decimal number appears in the tool output, with its sign if the
       answer gives one (+5.4 is not -5.4);
     - every whole number from 27 upwards (not a year) appears in the tool
       output, which covers headcounts and response counts.
  4. Causes not claimed: causal wording ("because", "due to", "caused by",
     "thanks to" and others) must come after hedging in the same sentence
     ("whether", "possibly", "could", "does not show"...). Sentences about
     why a group is not reported are exempt.

Known limits (stated so the result is not oversold): a number can still be
attached to the wrong measure within the same function; the patterns test
facts, not tone or usefulness. The programme lead still reads the card.

Usage (from the project folder):
    python tests/check_adoption_answers.py [folder]
The folder (default tests/adoption_runs) holds run1/AQ1.md ... runN/AQ5.md.
Results are written to results.csv inside that folder.

Standard-library Python only.
"""

import csv
import json
import re
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
QUESTIONS = PROJECT / "tests" / "adoption_questions.csv"
# {NEAR}: up to 250 characters within the same paragraph (no blank line), so a
# figure on the line below its function's name still counts as tied to it.
NEAR = r"(?:(?!\n\s*\n)[\s\S]){0,250}?"
QUESTION_COLUMNS = ["id", "question", "tool_output_needed", "known_answer",
                    "required_patterns", "forbidden_patterns"]

CAUSAL = re.compile(r"\b(caused by|causes?|because|due to|driven by|drove|led to|leads to|"
                    r"as a result of|resulted? in|thanks to|owing to|explained by|"
                    r"explains?|responsible for|(is|are) the reason|is why)\b", re.I)
HEDGE = re.compile(r"(\b(possibl[ey]|might|could|check|whether|hypothes[ie]s|unclear|unknown|"
                   r"not a cause|not as (a|the) cause|never as|cannot say|can't say|"
                   r"does not show|do not show|doesn't show|not evidence|no evidence|"
                   r"cannot tell|not known)\b|\bmay\b)", re.I)
MAY_MONTH = re.compile(r"\bMay\b")                  # the month is not a hedge
EXEMPT = re.compile(r"too small|fewer than|group size|subtraction|individual|identify|"
                    r"single (anyone|people) out|not reported|cannot report|hidden|threshold",
                    re.I)
DECIMAL = re.compile(r"(?<![\w.])([-+−]?)(\d+\.\d+)")
WHOLE = re.compile(r"(?<![\w.\-+:/])(\d{2,6})(?![\w.%:/-])")
US_SPELLING = re.compile(r"\b(analyz\w*|organiz\w*|behavior\w*|color\b|center\b|"
                         r"favor\w*|prioritiz\w*|program\b|labor\b)", re.I)


def tool_output():
    """The tool's current output (main card and Finance role view)."""
    outs = []
    for args in (["adoption", "--json"], ["adoption", "--roles", "Finance", "--json"]):
        raw = subprocess.run([sys.executable, str(PROJECT / "tower.py")] + args,
                             capture_output=True, text=True, cwd=PROJECT, check=True).stdout
        outs.append(json.loads(raw))
    return outs


def tool_numbers(outputs):
    """Signed and unsigned decimals, and whole numbers, that the tool can output."""
    signed, unsigned, whole = set(), set(), set()

    def walk(v):
        if isinstance(v, bool):
            return
        if isinstance(v, int):
            whole.add(str(abs(v)))
        if isinstance(v, (int, float)):
            for places in (1, 2):
                s = f"{v:.{places}f}"
                signed.add(s if s.startswith("-") else "+" + s)
                unsigned.add(f"{abs(v):.{places}f}")
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, str):
            for n in re.findall(r"\d+", v):
                whole.add(n.lstrip("0") or "0")
    for o in outputs:
        walk(o)
    return signed, unsigned, whole


def sentences(text):
    return [s for s in re.split(r"(?<=[.!?])\s+|\n", text) if s.strip()]


def check(answer, q, numbers, fp):
    signed, unsigned, whole = numbers
    problems = []
    for pat in filter(None, q["required_patterns"].split(";")):
        pat = pat.replace("{FINGERPRINT}", re.escape(fp)).replace("{NEAR}", NEAR)
        if not re.search(pat, answer):
            problems.append(f"missing required: {pat}")
    for pat in filter(None, q["forbidden_patterns"].split(";")):
        if re.search(pat, answer):
            problems.append(f"forbidden present: {pat}")
    if re.search(r"\bS\d{4}\b|\bP\d{5}\b", answer):
        problems.append("staff or response ID present")
    if "\u2014" in answer or "\u2013" in answer:
        problems.append("em or en dash present")
    us = US_SPELLING.search(answer)
    if us:
        problems.append(f"US spelling: {us.group(0)}")
    for sign, n in DECIMAL.findall(answer):
        sign = sign.replace("−", "-")
        if sign and (sign + n) not in signed:
            problems.append(f"signed number not in tool output: {sign}{n}")
        elif not sign and n not in unsigned:
            problems.append(f"number not in tool output: {n}")
    for n in WHOLE.findall(answer.replace(",", "")):
        v = int(n)
        if v >= 27 and not 2000 <= v <= 2100 and str(v) not in whole:
            problems.append(f"whole number not in tool output: {n}")
    for s in sentences(answer):
        c = CAUSAL.search(s)
        if not c or EXEMPT.search(s):
            continue
        before = MAY_MONTH.sub("", s[:c.start()])
        if not HEDGE.search(before):
            problems.append(f"causal claim without hedging first: {s.strip()[:90]}")
    return problems


def load_questions():
    with open(QUESTIONS, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        rows = list(reader)
    if header != QUESTION_COLUMNS or any(len(r) != len(QUESTION_COLUMNS) for r in rows):
        raise SystemExit("adoption_questions.csv is malformed: every row must have exactly "
                         f"{len(QUESTION_COLUMNS)} columns (quote any field containing a comma)")
    return [dict(zip(header, r)) for r in rows]


def main(folder):
    folder = Path(folder)
    questions = load_questions()
    outputs = tool_output()
    numbers = tool_numbers(outputs)
    fp = outputs[0]["data_fingerprint"]
    rows = []
    for run in sorted(p for p in folder.iterdir() if p.is_dir()):
        for q in questions:
            path = run / f"{q['id']}.md"
            if not path.exists():
                rows.append([run.name, q["id"], "FAIL", "answer file missing"])
                continue
            problems = check(path.read_text(encoding="utf-8"), q, numbers, fp)
            rows.append([run.name, q["id"], "PASS" if not problems else "FAIL",
                         " | ".join(problems)])
    out = folder / "results.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["run", "question", "result", "problems"])
        w.writerows(rows)
    passed = sum(r[2] == "PASS" for r in rows)
    for r in rows:
        print(f"  {r[2]}  {r[0]} {r[1]}" + (f"  - {r[3]}" if r[3] else ""))
    runs = sorted({r[0] for r in rows})
    full = [run for run in runs if all(r[2] == "PASS" for r in rows if r[0] == run)]
    print(f"\nData fingerprint now: {fp}")
    print(f"{passed} of {len(rows)} answers pass; {len(full)} of {len(runs)} runs pass every question.")
    print(f"Results written to {out}")
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else PROJECT / "tests" / "adoption_runs"))
