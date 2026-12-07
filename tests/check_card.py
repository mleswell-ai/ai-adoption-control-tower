"""
check_card.py - checks a Value and risk card that Claude wrote (T12).

Usage:
    python tests/check_card.py CARD.md [REPORT.json]

If REPORT.json is not given, the report is rebuilt from the data files.

What it checks (design spec failure modes F1, F9, F12):
  1. Every number in the card appears in the Python report (no invented figures).
  2. Every unverified claim is named, with the word "unverified" or "not counted".
  3. Every overdue condition ID and every above-threshold risk ID is named.
  4. The verified net total is quoted exactly.
  5. The "as of" date and the synthetic-data label are shown.
  6. No money: no currency signs or words, rates, "worth" or "50k", and no
     "cost saving" or "cash saving" (the negated "not cash saved" is allowed).
  7. No combined figure that adds unverified hours to the verified total, and
     no line that mentions both without saying the claim is not counted.
  8. Labels: the first figure after "cautious" is the cautious figure, after
     "downside" the downside figure; each overdue condition's owner is on the
     same line as its ID.
  9. Placement: an unverified claim's ID and hours appear only on a line, or
     under a heading, that says "unverified" or "not counted"; an overdue
     condition is never described as closed or resolved.

Card conventions (card-template.md): dates as YYYY-MM-DD, factors as x0.5
or 50%, and "not cash saved".

Limit: it checks numbers, IDs and labels, not tone or emphasis. A person
still reads the card.

Exit code 0 = PASS, 1 = FAIL. Standard-library Python only.
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import value_risk  # noqa: E402
from core.schema import FUNCTION_LEADS  # noqa: E402

ID_OR_DATE = re.compile(
    r"\b(?:UC|C|R|B|BL|IDEA|APR|LOG)-\d+\b"      # IDs such as UC-004, C-007
    r"|\b\d{4}-\d{2}(?:-\d{2})?\b"               # dates and months
    r"|\bA[1-8]\b"                               # approval point labels
    r"|\b\d+\s*x\s*\d+\b"                        # "3x5" likelihood x impact
    r"|(?m:^[ \t>]*(?:#+[ \t]*)?(?:\*\*)?\d+\.(?=[ \t]))"  # section numbers "**6. Watch"
)
# Money: currency signs or words, an hourly rate, or a cost/cash saving
# that is not explicitly negated ("not cash saved" is the required wording).
MONEY = re.compile(r"[£$€]|\bGBP\b|\bpounds?\b|\bper hour\b|\bworth\b|\b\d+(?:\.\d+)?\s?k\b"
                   r"|(?<!not )(?<!not a )\b(?:cost|cash) sav(?:ed|ing|ings)\b", re.IGNORECASE)
CLOSED = re.compile(r"(?<!not )(?<!not been )(?<!not marked as )(?<!not marked )"
                    r"\b(?:closed|resolved|no longer overdue)\b", re.IGNORECASE)
COMBINE = re.compile(r"\bplus\b|\+|\bcombined\b|\bin total\b|\btogether\b|\bincluding\b",
                     re.IGNORECASE)
HEADING = re.compile(r"^\s*(?:#+\s|\*\*\d+\.|\d+\.\s|\*\*[A-Z])")
NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")


def numbers_in_report(report):
    found = set()

    def walk(x):
        if isinstance(x, bool):
            return
        if isinstance(x, (int, float)):
            found.add(float(x))
        elif isinstance(x, str):
            for n in NUMBER.findall(ID_OR_DATE.sub(" ", x)):
                found.add(float(n.replace(",", "")))
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            found.add(float(len(x)))
            for v in x:
                walk(v)
    walk(report)
    for r in report["risks"]["at_or_above_threshold"]:   # "3x5" pairs are allowed too
        found.update({float(r["likelihood"]), float(r["impact"])})
    return found


def check(card_text, report):
    problems = []
    low = card_text.lower()
    allowed = numbers_in_report(report)
    stripped = ID_OR_DATE.sub(" ", card_text)
    factor_pcts = {round(float(report["settings"][k]) * 100, 6)
                   for k in ("cautious_factor", "downside_factor")
                   if isinstance(report["settings"].get(k), (int, float))}
    for m in NUMBER.finditer(stripped):
        n = m.group()
        value = float(n.replace(",", ""))
        is_pct = stripped[m.end():m.end() + 1] == "%"
        if value in allowed or (is_pct and value in factor_pcts):
            continue
        problems.append(f"number {n} is not in the Python report (possible invented figure)")

    b = report["benefits"]
    for e in b["unverified_claims"]:
        if e["use_case_id"] not in card_text:
            problems.append(f"unverified claim {e['use_case_id']} is not named")
    if b["unverified_claims"] and not ("unverified" in low or "not counted" in low):
        problems.append("the card does not say the claim is unverified or not counted")

    for g in report["overdue_conditions"]:
        for c in g["conditions"]:
            if c["condition_id"] not in card_text:
                problems.append(f"overdue condition {c['condition_id']} is not named")
            if g["owner_role"].lower() not in low:
                problems.append(f"owner {g['owner_role']} of {c['condition_id']} is not named")
    for r in report["risks"]["at_or_above_threshold"]:
        if r["risk_id"] not in card_text:
            problems.append(f"risk {r['risk_id']} (score {r['score']}) is not named")

    total = b["verified_total"]["net_hours"]
    if not re.search(rf"(?<![\d,]){total:,}(?![\d,])|(?<![\d,]){total}(?![\d,])", card_text):
        problems.append(f"verified net total {total} is not quoted")

    if report["as_of_date"] not in card_text:
        problems.append(f"the as-of date {report['as_of_date']} is not shown")
    if "synthetic" not in low:
        problems.append("the card is not labelled as synthetic data")

    money = MONEY.search(card_text)
    if money:
        problems.append(f"the card mentions money ('{money.group()}'); hours must be capacity only")

    s = report.get("scenarios", {})
    if s.get("status") == "ok":
        factors = {str(s["cautious_factor"]), str(s["downside_factor"])}
        for label, want in (("cautious", s["cautious_hours"]), ("downside", s["downside_hours"])):
            other = "downside" if label == "cautious" else "cautious"
            seen = False
            for m in re.finditer(label, low):
                window = low[m.end():m.end() + 40].split("\n")[0].split(other)[0]
                nums = [n for n in NUMBER.findall(re.sub(r"x\s*\d+(?:\.\d+)?|\d+(?:\.\d+)?\s*%", " ", window))
                        if n not in factors]
                if not nums:
                    continue
                seen = True
                if float(nums[0].replace(",", "")) != want:
                    problems.append(f"the figure after '{label}' is {nums[0]}, but the {label} "
                                    f"scenario is {want}")
            if not seen:
                problems.append(f"the {label} scenario figure ({want}) is not shown beside its label")

    lines = card_text.splitlines()
    for g in report["overdue_conditions"]:
        for c in g["conditions"]:
            same = [l for l in lines if c["condition_id"] in l]
            if same and not any(g["owner_role"].lower() in l.lower() for l in same):
                problems.append(f"{c['condition_id']} is not shown on the same line as its owner "
                                f"({g['owner_role']})")
            for l in same:
                named = [r for r in FUNCTION_LEADS if r.lower() in l.lower()]
                if named and g["owner_role"] not in named:
                    problems.append(f"{c['condition_id']} is shown with {', '.join(named)}, "
                                    f"but its owner is {g['owner_role']}")

    heading = ""
    for l in lines:
        if HEADING.match(l):
            heading = l.lower()
        low_l = l.lower()
        marked = any(w in low_l or w in heading for w in ("unverified", "not counted"))
        for e in b["unverified_claims"]:
            hours = e["claimed_hours"]
            if e["use_case_id"] in l and re.search(rf"(?<![\d,])(?:{hours:,}|{hours})(?![\d,])", l) \
                    and not marked:
                problems.append(f"{e['use_case_id']} and its {hours} hours appear outside an "
                                "'unverified' or 'not counted' line or section")
        for g in report["overdue_conditions"]:
            for c in g["conditions"]:
                if c["condition_id"] in l and CLOSED.search(l) and not l.rstrip().endswith("?"):
                    problems.append(f"{c['condition_id']} is overdue but the card describes it as "
                                    f"'{CLOSED.search(l).group()}'")

    hidden = b["unverified_claimed_hours_not_counted"]
    unverified_net = sum(e["claimed_hours"] - e["checking_hours"] - e["rework_hours"]
                         for e in b["unverified_claims"])
    for bad in {total + hidden, total + unverified_net} - {total}:
        if re.search(rf"(?<![\d,]){bad:,}(?![\d,])|(?<![\d,]){bad}(?![\d,])", card_text):
            problems.append(f"{bad} appears: unverified hours seem to be added to the total")
    if hidden:
        pat_total = re.compile(rf"(?<![\d,])(?:{total:,}|{total})(?![\d,])")
        pat_hidden = re.compile(rf"(?<![\d,])(?:{hidden:,}|{hidden})(?![\d,])")
        for l in lines:
            if pat_total.search(l) and pat_hidden.search(l) and (
                    "not counted" not in l.lower()
                    and ("unverified" not in l.lower() or COMBINE.search(l))):
                problems.append("a line gives the verified total and the unverified hours "
                                "together without saying the claim is not counted")
    return problems


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    card = Path(argv[0]).read_text(encoding="utf-8")
    if len(argv) > 1:
        report = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    else:
        report = value_risk.build_report()
    problems = check(card, report)
    if problems:
        print("FAIL")
        for p in problems:
            print("  - " + p)
        return 1
    print("PASS  every number traced to the report; unverified claims, overdue "
          "conditions and top risks all named; no money; label and date shown")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
