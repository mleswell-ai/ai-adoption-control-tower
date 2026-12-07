"""
Deliberate-fault check for the Reviewer and review loop (T35).

Each fault is planted in a fresh scratch copy of the project (only the named
folders and files below, never the real modules), then the T35 test
modules are run in the copy. A fault is CAUGHT if the run exits non-zero or
times out. A timeout is reported separately, because it is not an assertion.
The text to replace must be present exactly once, so a fault that no longer
applies is reported as an error and never silently skipped.

Run from the project folder:  python tests/mutation_check_t35.py
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = 300
COPY_DIRS = ["core", "tools", "agents", "knowledge", "rules", "data", "data_v2", "derived"]
COPY_FILES = ["load_data.py", "tower.py"]
TEST_FILES = ["__init__.py", "test_runtime.py", "test_reviewer.py", "test_review_loop.py",
              "test_change_v2.py", "test_review_submit.py", "test_session_client.py"]
TEST_DIRS = ["fixtures"]          # imported by test_change_v2 (tests/fixtures/change)
CMD = [sys.executable, "-m", "unittest", "tests.test_reviewer", "tests.test_review_loop",
       "tests.test_change_v2", "tests.test_review_submit", "tests.test_session_client"]
IGNORE = shutil.ignore_patterns("__pycache__", ".git")

# (file, exact text, replacement, label)
M = [
 ("core/review_loop.py", "res = review_fn(pack, draft, check_result,",
  'res = review_fn(pack, draft + "\\nDRAFTER NOTES: " + str(feedback), check_result,',
  "1 Reviewer sees the drafting messages"),
 ("core/review_loop.py", "max_drafts = 1 + MAX_REVISIONS", "max_drafts = 1 + 50",
  "2 no loop limit"),
 ("core/review_loop.py", "        checked = check_fn(draft)\n", "        checked = []\n",
  "3 code check skipped before the Reviewer"),
 ("core/reviewer.py", 'if not f["evidence"].strip():', "if False:",
  "4 empty evidence accepted"),
 ("core/reviewer.py", 'return sev == "critical" or (sev == "major" and f.get("type") not in ADVISORY_AT_MAJOR)',
  'return sev == "critical"',
  "5 pass accepted with a major finding"),   # target moved to blocks() in the T14 fix round
 ("core/reviewer.py", "elif sentence not in norm_draft:", "elif False:",
  "6 sentence not in the draft accepted"),
 ("core/reviewer.py", 'runtime.Agent("reviewer", prompt, [], max_steps=1,',
  'runtime.Agent("reviewer", prompt, [], max_steps=3,',
  "7a Reviewer given more than one step"),
 ("core/reviewer.py", 'runtime.Agent("reviewer", prompt, [], max_steps=1,',
  'runtime.Agent("reviewer", prompt, ["evidence_pack"], max_steps=1,',
  "7b Reviewer given a tool"),
 ("core/reviewer.py", '    return "\\n\\n".join(parts)\n',
  '    if prior_findings is not None:\n        parts.append("Previous verdict: fail")\n'
  '    return "\\n\\n".join(parts)\n',
  "8 round 2 receives the earlier verdict"),
 ("core/reviewer.py", '        out["error"] = str(e)\n        return out\n',
  '        out["error"] = str(e)\n        out["verdict"] = "pass"\n        return out\n',
  "9a malformed verdict treated as pass (reviewer)"),
 ("core/review_loop.py", 'if verdict not in ("pass", "fail"):\n            verdict = "invalid"\n',
  'if verdict not in ("pass", "fail"):\n            verdict = "pass"\n',
  "9b unknown verdict treated as pass (loop)"),
 ("tools/change_tools.py", "if name != expected:", "if False:",
  "10 change v2 tool order not enforced"),
 ("tools/change_tools.py", "    reason = scrub(reason, names)[:REASON_LIMIT]\n",
  '    reason = " ".join(str(reason or "").split())[:REASON_LIMIT]\n',
  "11a past reasons not name-scrubbed"),
 ("tools/change_tools.py", "    reason = scrub(reason, names)[:REASON_LIMIT]\n",
  "    reason = scrub(reason, names)\n",
  "11b past reasons not cut to 300 characters"),
 ("core/change_v2.py",
  '    if not pack["plan_indicated"]:\n        return dict(out, status="no_plan", reason=pack["no_plan_reason"])\n',
  "", "12 no-plan pack still makes a model call"),
 ("core/review_loop.py", '    return ""', '    if status == "passed":\n        return "Independent review passed."\n    return ""',
  "13 a pass adds text to the approval card"),
 ("core/reviewer.py", "    pack, draft, prior_findings = redact_inputs(pack, draft, prior_findings, names)\n", "",
  "14 Reviewer input not redacted"),
 ("core/reviewer.py", "if SEVERITIES.index(f[\"severity\"]) > SEVERITIES.index(floor):", "if False:",
  "15 severity floors not enforced"),
 ("core/reviewer.py", "if omitted < len(obj[\"omitted_counter_evidence\"]):", "if False:",
  "16 omitted counter-evidence items need no finding"),
 ("core/reviewer.py", "if len(findings) - omitted < len(obj[\"unsupported_claims\"]):", "if False:",
  "17 unsupported claims need no finding"),
 ("core/change_v2.py", "    feedback = trace._redact_obj(feedback, names)\n", "",
  "18 drafter feedback not redacted"),
 ("tools/session_client.py", "        outbound_check(body, self.blocked_names)      # same refusal as LiveClient\n", "",
  "19 FileClient skips the outbound name check"),
 ("core/review_submit.py", 'if result["status"] == "check_failed":', 'if result["status"] in ("check_failed", "review_failed"):',
  "20 review_failed plan never reaches A3"),
 ("core/review_submit.py", 'if result.get("status") == "review_failed" else ""', 'if False else ""',
  "21 failed review not shown on the card"),
 ("tools/change_tools.py", "        return trace._redact_obj(pack, runtime.blocked_names(project_dir))\n", "        return pack\n",
  "22 evidence_pack result carries approver names"),
 ("core/change_v2.py", "        text = with_header(pack, res.final_text)\n", "        text = res.final_text\n",
  "23 plan header not written by code"),
]


def copy_project(dest):
    for d in COPY_DIRS:
        if (ROOT / d).is_dir():
            shutil.copytree(ROOT / d, dest / d, ignore=IGNORE)
    for f in COPY_FILES:
        shutil.copy2(ROOT / f, dest / f)
    (dest / "tests").mkdir()
    for f in TEST_FILES:
        if (ROOT / "tests" / f).is_file():
            shutil.copy2(ROOT / "tests" / f, dest / "tests" / f)
    for d in TEST_DIRS:
        if (ROOT / "tests" / d).is_dir():
            shutil.copytree(ROOT / "tests" / d, dest / "tests" / d, ignore=IGNORE)


def run_fault(rel, old, new):
    """Returns ("error"|"caught"|"timeout"|"missed", detail)."""
    tmp = Path(tempfile.mkdtemp(prefix="t35_mut_"))
    try:
        copy_project(tmp)
        target = tmp / rel
        src = target.read_bytes().decode("utf-8").replace("\r\n", "\n")
        n = src.count(old)
        if n != 1:
            return "error", f"fault target found {n} times (need exactly 1)"
        target.write_bytes(src.replace(old, new, 1).encode("utf-8"))
        try:
            r = subprocess.run(CMD, cwd=tmp, capture_output=True, text=True, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            return "timeout", "caught by timeout, not by an assertion"
        if r.returncode != 0:
            return "caught", "assertion or error, exit " + str(r.returncode)
        return "missed", "all tests passed"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    caught = 0
    rows = []
    only = sys.argv[1:]            # optional: run only faults whose label starts with one of these
    faults = [m for m in M if not only or m[3].split()[0] in only]
    for rel, old, new, label in faults:
        status, detail = run_fault(rel, old, new)
        caught += status in ("caught", "timeout")
        tag = {"caught": "CAUGHT ", "timeout": "CAUGHT*", "missed": "MISSED ", "error": "ERROR  "}[status]
        print(f"{tag} {label}  [{rel}]  {detail}", flush=True)
        rows.append(status)
    print(f"{caught} of {len(faults)} deliberate faults caught"
          + (" (* = caught by timeout, not by an assertion)" if "timeout" in rows else ""))
    sys.exit(0 if caught == len(faults) else 1)


if __name__ == "__main__":
    main()
