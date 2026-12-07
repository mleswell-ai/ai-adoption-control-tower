"""
Mutation check for the T11 tests: breaks one rule at a time in the code and
confirms the tests then fail. Run it on a COPY of the project (it edits and
restores files):   python tests/mutation_check_change.py

Standard-library Python only.
"""
import subprocess, shutil, sys
muts = [
 ("core/change.py", 'hit = capability["gap_to_rest_points"] <= -change_settings', 'hit = capability["gap_to_rest_points"] < -change_settings'),
 ("core/change.py", 'return gap * adoption.UNHELPFUL_DIRECTION[measure] >= threshold - 1e-9', 'return gap * adoption.UNHELPFUL_DIRECTION[measure] >= threshold + 0.2'),
 ("core/change.py", 'if apr["approval_type"] == "A4" and apr["approver_role"] != f"{function} lead":', 'if False:'),
 ("core/plan_check.py", 'if abs(float(m.group().replace(",", ""))) in only_roles:', 'if False:'),
 ("core/plan_check.py", 'if dates and dates[0] not in how:', 'if False:'),
 ("core/plan_check.py", 'if words > MAX_WORDS:', 'if False:'),
 ("core/change.py", 'if leading and function not in leading:', 'if leading:'),
 ("core/change.py", 'hit = status in ("Stalling", "Watch")', 'hit = status in ("Stalling",)'),
 ("core/pathway.py", 'if rate < bands["bronze_below"]:', 'if rate <= bands["bronze_below"]:'),
 ("core/change.py", 'if file_fingerprint(path) != fp:', 'if False:'),
 ("core/plan_check.py", 'if DECISION_CLAIM.search(s) and not CONFIRM_IN_WRITING.search(s):', 'if False:'),
 ("core/change.py", 'if letters(reason) in a3_reasons:', 'if False:'),
 ("core/plan_check.py", 'if JOB_TOPIC.search(plain) and not PLACEHOLDER.search(s):', 'if False:'),
 ("core/plan_check.py", 'def _governed(sentence, match, cancel, words=5):', 'def _governed(sentence, match, cancel, words=30):'),
 ("core/plan_check.py", 'STATUTE_SECTION = re.compile(r"(?<=\\bAct (?:19|20)\\d\\d, )s\\.\\s?\\d+[A-Z]?\\b")', 'STATUTE_SECTION = re.compile(r"\\bs\\.\\s?\\d+[A-Z]?\\b|\\bsection \\d+[A-Z]?\\b", re.IGNORECASE)'),
 ("core/plan_check.py", 'if INVENTED_CONFIRMATION.search(s) and not PLACEHOLDER.search(s):', 'if False:'),
]
for f, a, b in muts:
    src = open(f).read()
    assert a in src, (f, a)
    open(f, "w").write(src.replace(a, b, 1))
    r = subprocess.run([sys.executable, "-m", "unittest", "tests.test_change", "tests.test_change_adversarial"],
                       capture_output=True, text=True)
    print(("CAUGHT " if r.returncode else "MISSED ") + a[:70])
    open(f, "w").write(src)
