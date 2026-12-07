"""
The 10 routing tests for the Chief of Staff (T13).

    python tests/run_routing_tests.py

Reads tests/routing_tests.csv (expected answers fixed before the run),
routes each request with core/router.py and writes tests/routing_results.csv
with case, expected, actual and PASS or FAIL - the results-sheet format T14
uses. Writes nothing to the Decision Log. Exit code 0 only if all pass.

Two requests are ambiguous and two are out of scope, because routers are good
at choosing between known routes and poor at noticing a request that fits
none (Larson et al., 2019, EMNLP; decision 27, R13.1).

Standard-library Python only.
"""

import csv
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

from core import router  # noqa: E402

CASES = PROJECT / "tests" / "routing_tests.csv"
RESULTS = PROJECT / "tests" / "routing_results.csv"


def expected_of(c):
    return {"status": c["expected_status"], "intent": c["expected_intent"],
            "function": c["expected_function"], "handlers": c["expected_handlers"]}


def actual_of(r):
    return {"status": r["status"], "intent": r["intent_id"], "function": r["function"],
            "handlers": " > ".join(r["handlers"])}


def run(project_dir=PROJECT, cases_path=CASES, results_path=RESULTS, out=print):
    with open(cases_path, newline="", encoding="utf-8") as f:
        cases = list(csv.DictReader(f))
    rows, passed = [], 0
    for c in cases:
        r = router.route(c["request"], project_dir)
        exp, act = expected_of(c), actual_of(r)
        ok = exp == act
        passed += ok
        rows.append({"case": c["test_id"], "kind": c["kind"], "request": c["request"],
                     "expected": "; ".join(f"{k}={v}" for k, v in exp.items() if v),
                     "actual": "; ".join(f"{k}={v}" for k, v in act.items() if v),
                     "pass_fail": "PASS" if ok else "FAIL", "fix_applied": ""})
        out(f"{'PASS' if ok else 'FAIL'}  {c['test_id']}  {c['kind']:<13} {c['request'][:58]:<58} "
            f"-> {r['status']} {r['intent_id']} {r['function']}".rstrip())
    with open(results_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    out(f"\n{passed} of {len(cases)} routing tests pass (routing.csv {router.fingerprint(project_dir)}).")
    return passed, len(cases)


if __name__ == "__main__":
    p, n = run()
    sys.exit(0 if p == n else 1)
