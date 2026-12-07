"""Checks that the test cases are strong enough to catch mistakes in the rules.

For each rule it makes one deliberate fault (raising or lowering that rule's
tier), reruns all test cases and reports whether any case fails. A fault that
no case catches shows a rule whose tier is never decisive on its own.
Also checks that bad input is rejected and that results are repeatable.

Usage: python tests/check_test_strength.py
"""
import copy
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.triage import apply_rules, load_rules, TriageError  # noqa: E402

AS_OF = "2026-12-03"
# Rules that can never decide a tier on their own, by design (see rules.md):
# AM10 (people not told) always fires with AM1 or RD1, and RD8 (automated
# decision unknown) always fires with RD3, because consistency check K2 makes
# a possible automated decision about a person also a decision about them.
EXPECTED_BACKSTOPS = {"AM10", "RD8"}

# Probes: single inputs that test a rule the 40 scenario cases cannot make
# decisive. Each is (description, overrides on a low-risk base idea, expected tier).
BASE = {"function": "Technology", "data_types": "internal", "client_data": "N", "personal_data": "N",
        "special_category": "N", "automated_decision": "N", "people_decision": "N", "monitoring": "N",
        "regulated_output": "none", "external_publication": "N", "client_facing": "N",
        "vendor": "Microsoft 365 Copilot", "vendor_status": "approved_platform", "human_review": "Y",
        "autonomy": "content_only", "scale": "team", "people_told": "Not applicable"}
PROBES = [
    ("RD10: public-facing tool from an unassessed supplier, answers checked", {"data_types": "public", "client_facing": "Y", "vendor": "New vendor", "vendor_status": "unassessed"}, "Red"),
]


def split(t):
    return {x.strip() for x in t.split(";") if x.strip()}


def failures(rules, cases):
    n = 0
    for _, over, tier in PROBES:
        if apply_rules(dict(BASE, **over), rules, AS_OF)["tier"] != tier:
            n += 1
    for c in cases:
        r = apply_rules(c, rules, AS_OF)
        if r["tier"] != c["expected_tier"] or {x["id"] for x in r["conditions"]} != split(c["expected_conditions"]):
            n += 1
    return n


def main():
    base = load_rules()
    with open(ROOT / "tests" / "triage_tests.csv", encoding="utf-8") as f:
        cases = list(csv.DictReader(f))
    uncaught = []
    for rule in base["rules"]:
        m = copy.deepcopy(base)
        for r in m["rules"]:
            if r["id"] == rule["id"]:
                r["tier"] = 1 if r["tier"] > 1 else 2
        if failures(m, cases) == 0:
            uncaught.append(rule["id"])
    for k in (2, 4):
        m = copy.deepcopy(base)
        m["combine"]["min_amber_rules"] = k
        if failures(m, cases) == 0:
            uncaught.append(f"combine threshold {k}")
    total = len(base["rules"]) + 2
    print(f"Deliberate faults caught: {total - len(uncaught)} of {total} ({len(cases)} cases plus {len(PROBES)} probe)")
    unexpected = [u for u in uncaught if u not in EXPECTED_BACKSTOPS]
    print("Not caught (backstop rules, expected):", sorted(set(uncaught) & EXPECTED_BACKSTOPS))
    if unexpected:
        print("Not caught (UNEXPECTED):", unexpected)

    bad_inputs = [{}, dict(cases[0], client_data="maybe"),
                  {k: v for k, v in cases[0].items() if k != "human_review"},
                  dict(BASE, personal_data="Y", people_told="Not applicable"),    # consistency check K1
                  dict(BASE, automated_decision="Unknown", people_decision="N")]  # consistency check K2
    rejected = 0
    for bad in bad_inputs:
        try:
            apply_rules(bad, base, AS_OF)
        except TriageError:
            rejected += 1
    print(f"Invalid inputs rejected: {rejected} of {len(bad_inputs)}")

    first = [json.dumps(apply_rules(c, base, AS_OF), sort_keys=True) for c in cases]
    second = [json.dumps(apply_rules(c, load_rules(), AS_OF), sort_keys=True) for c in cases]
    print("Same answers on a second run:", first == second)
    ok = not unexpected and rejected == len(bad_inputs) and first == second
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
