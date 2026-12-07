"""
Mutation check for the T13 tests (R14.7): breaks one control at a time in the
Chief of Staff code and confirms the tests then fail. It works on a throwaway
COPY of the project, so your files are never edited:

    python tests/mutation_check_chief_of_staff.py

Planting small faults and checking the tests catch them is a recognised way
to show a test suite can find real faults (Just et al., 2014, FSE).

Standard-library Python only.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
MUTANTS = [
    ("core/router.py", 'if len(matches) > 1:', 'if False:', "a tie is guessed, not clarified"),
    ("core/router.py", 'if refuse:', 'if False:', "requests to act are routed, not refused"),
    ("core/router.py", 'if len(named) != 1:', 'if not named:', "R4 with two functions is guessed"),
    ("core/router.py", 'gap = 0 if refuse_row else MAX_GAP', 'gap = MAX_GAP',
     "refusal phrases matched loosely"),
    ("core/router.py", 'if REFUSE_INTENT not in seen:', 'if False:', "row R0 can be deleted"),
    ("core/router.py", 'unknown = [h for h in r["handler_list"] if h not in HANDLERS]', 'unknown = []',
     "unknown handlers allowed"),
    ("core/pack.py", 'if handlers != expected:', 'if False:', "handler order can be changed"),
    ("core/pack.py", 'for status in ("Stalling", "Watch"):', 'for status in ("Watch", "Stalling"):',
     "top issue prefers Watch"),
    ("core/pack.py", 'unmatched = sorted(found - allowed_numbers(run, dec))', 'unmatched = []',
     "provenance check off"),
    ("core/pack.py", 'return {"needed": ranked[:MAX_DECISIONS]', 'return {"needed": ranked[:5]',
     "decisions cap lifted"),
    ("core/pack.py", 'items.append((3, f"{999999 - c[\'days_overdue\']:06d}", {',
     'items.append((3, f"{c[\'days_overdue\']:06d}", {', "overdue conditions in the wrong order"),
    ("core/pack.py", 'if not checked:', 'if False:', "A5 approved without the check question"),
    ("core/pack.py", 'if MISMATCH.search(checked):', 'if False:', "A5 approved after a mismatch"),
    ("core/pack.py", 'if given != expected:', 'if not given & expected:', "A5 check accepts extra figures"),
    ("core/pack.py", 'if given != expected:', 'if False:', "A5 check need not match the source figure"),
    ("core/router.py", 'if approved != fingerprint(project_dir):', 'if False:', "unapproved routing change accepted"),
    ("core/router.py", 'text = own_words if refuse_row else request', 'text = request',
     "idea text checked as if it were an instruction"),
    ("core/router.py", 'if len(str(request or "")) > MAX_REQUEST:', 'if False:', "over-long requests cut silently"),
    ("core/router.py", 'text = text.replace("business development and marketing", FULL_NAME_TOKEN)', 'pass',
     "full function name not matched"),
    ("core/pack.py", 'if re.search(r"\\d", IDENTIFIER.sub(" ", text)) or NUMBER_WORDS.search(text):',
     'if re.search(r"\\d", IDENTIFIER.sub(" ", text)):', "figures in words allowed"),
    ("core/pack.py", 'if RISE.search(words) and st in ("Stalling", "Watch", "Below target"):', 'if False:',
     "a stalling function described as rising"),
    ("core/pack.py", 'if any(ch in text for ch in DASHES):\n            problems.append(f"the {label}',
     'if False:\n            problems.append(f"the {label}', "em dash allowed in the narrative"),
    ("core/pack.py", 'if n > MAX_WORDS:', 'if False:', "one-page limit off"),
    ("core/change.py", 'raise ChangeError(f"{a3[\'item_ref\']} from {pack[\'pack_id\']} is already waiting',
     'pass  # raise ChangeError(f"{a3[\'item_ref\']} from {pack[\'pack_id\']} is already waiting',
     "duplicate plans allowed"),
    ("core/pack.py", '        if not _still_current(run, project_dir):\n            raise PackError("The data or settings',
     '        if False:\n            raise PackError("The data or settings', "stale pack approved"),
    ("core/pack.py", 'if "RUN-" + _sha(_canon(body))[:12] != run_id:', 'if False:', "edited run file accepted"),
    ("core/pack.py", 'if file_fingerprint(path) != fp:', 'if False:', "edited frozen pack accepted"),
    ("core/pack.py", 'hit = CAUSAL.search(text)', 'hit = None', "causes stated as fact allowed"),
    ("core/pack.py", 'hit = MONEY.search(text)', 'hit = None', "money claims allowed"),
    ("core/pack.py", 'return {"status": "not available", "reason": f"{type(e).__name__}: {e}"[:300]}',
     'raise', "a specialist failure stops the pack instead of showing not available"),
    ("core/pack.py", 'and _run_of(a, project_dir) == run_id:', 'and False:', "same run submitted twice"),
    ("core/decision_log.py", 'parts.append("routing " +', 'parts.append("table " +',
     "routing fingerprint missing from log rows"),
]


def main():
    caught = 0
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "ct"
        shutil.copytree(PROJECT, copy, ignore=shutil.ignore_patterns("__pycache__", "*.zip", "_to_delete",
                                                                     "adoption_runs*", "archive"))
        for f, a, b, what in MUTANTS:
            path = copy / f
            src = path.read_text(encoding="utf-8")
            if a not in src:
                print(f"NOT FOUND  {what}")
                continue
            path.write_text(src.replace(a, b, 1), encoding="utf-8")
            r = subprocess.run([sys.executable, "-m", "unittest", "tests.test_chief_of_staff"],
                               cwd=copy, capture_output=True, text=True)
            ok = r.returncode != 0
            caught += ok
            print(("CAUGHT " if ok else "MISSED ") + f" {what}")
            path.write_text(src, encoding="utf-8")
    print(f"\n{caught} of {len(MUTANTS)} planted faults caught.")
    return caught == len(MUTANTS)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
