"""Runs the triage test cases and reports PASS or FAIL for each.

A case passes only if all of these match:
  - the tier
  - the sign-off route (the route for that tier in rules.json)
  - the exact set of conditions
  - every expected key rule fired (other rules may also fire)
It also checks that every condition has a named owner and a due date.

Usage (from the project folder):
    python tests/run_triage_tests.py
Writes tests/triage_results.csv. Exit code 0 only if every case passes.
"""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.triage import apply_rules, load_rules, TriageError  # noqa: E402

AS_OF = "2026-12-03"   # fixed date so due dates are reproducible
CASES = ROOT / "tests" / "triage_tests.csv"
RESULTS = ROOT / "tests" / "triage_results.csv"


def split(text):
    return [x.strip() for x in text.split(";") if x.strip()]


def main():
    rules = load_rules()
    route_for = {t["name"]: t["route"] for t in rules["tiers"]}
    rows, passed = [], 0
    with open(CASES, encoding="utf-8") as f:
        cases = list(csv.DictReader(f))
    for case in cases:
        problems = []
        try:
            r = apply_rules(case, rules, AS_OF)
        except TriageError as e:
            r, problems = None, [f"error: {e}"]
        if r:
            if r["tier"] != case["expected_tier"]:
                problems.append(f"tier {r['tier']} != {case['expected_tier']}")
            if r["route"] != route_for[case["expected_tier"]]:
                problems.append(f"route '{r['route']}'")
            got_c = {c["id"] for c in r["conditions"]}
            want_c = set(split(case["expected_conditions"]))
            if got_c != want_c:
                problems.append(f"conditions extra {sorted(got_c - want_c)} missing {sorted(want_c - got_c)}")
            missing = set(split(case["expected_key_rules"])) - set(r["rules_fired"])
            if missing:
                problems.append(f"key rules not fired {sorted(missing)}")
            for c in r["conditions"]:
                if "{" in c["owner_role"] or not c["owner_role"] or not c["due_date"]:
                    problems.append(f"{c['id']} owner or due date missing")
        ok = not problems
        passed += ok
        rows.append({
            "test_id": case["test_id"], "title": case["title"],
            "expected_tier": case["expected_tier"], "actual_tier": r["tier"] if r else "",
            "expected_conditions": case["expected_conditions"],
            "actual_conditions": "; ".join(c["id"] for c in r["conditions"]) if r else "",
            "rules_fired": "; ".join(r["rules_fired"]) if r else "",
            "result": "PASS" if ok else "FAIL", "problems": " | ".join(problems)})
        print(f"{case['test_id']}  {'PASS' if ok else 'FAIL'}  {case['expected_tier']:<13} {case['title']}"
              + ("" if ok else "\n      " + " | ".join(problems)))
    with open(RESULTS, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    tiers = {}
    for c in cases:
        tiers[c["expected_tier"]] = tiers.get(c["expected_tier"], 0) + 1
    print(f"\n{passed} of {len(cases)} passed. Expected tiers: {tiers}. "
          f"Borderline cases: {sum(c['borderline'] == 'Y' for c in cases)}. Rules version {rules['version']}.")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
