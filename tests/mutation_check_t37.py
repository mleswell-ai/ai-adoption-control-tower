"""
Deliberate-fault check for the T37 Chief of Staff v2 modules.

Each fault is planted in a fresh scratch copy of the project (only the named
folders and files below, never the real modules), then the T37 test modules
are run in the copy. A fault is CAUGHT if the run exits non-zero. A run that
times out is counted separately (CAUGHT BY TIMEOUT), because a timeout is not
an assertion. The text to replace must be present exactly once, so a fault
that no longer applies is reported as an ERROR and never silently skipped.

Run from the project folder:
    python tests/mutation_check_t37.py            all faults
    python tests/mutation_check_t37.py 5 11       only faults 5 and 11 (a smoke run)

Modelled on tests/mutation_check_t35.py. Standard-library Python only.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = 900
COPY_DIRS = ["core", "tools", "agents", "knowledge", "rules", "data", "data_v2", "derived"]
COPY_FILES = ["load_data.py", "tower.py", "data-dictionary.md"]
T37_MODULES = ["test_flags", "test_router_v2", "test_cos_instructions", "test_plan", "test_wave",
               "test_pack_v2", "test_pack_run", "test_t37_integration"]
# Support files the T37 modules import (helpers, scripted clients, a plan fixture).
SUPPORT_FILES = ["__init__.py", "test_runtime.py", "test_change_v2.py", "t37_helpers.py",
                 "routing_tests.csv", "run_routing_tests.py", "test_review_submit.py", "test_chief_of_staff.py",
                 "check_steering_run_v2.py",
                 "rmtree_helper.py", "t41_weeks.py", "system_check.py"]   # t41_weeks/system_check: test_pack_run later-week test
TEST_DIRS = ["fixtures"]
SNAPSHOT_WEEKS = ["week_26", "week_29"]    # t41_weeks.overlay(p, 29) reads week_29 and week_26 only
PRESENT = [m for m in T37_MODULES if (ROOT / "tests" / (m + ".py")).is_file()]
CMD = [sys.executable, "-m", "unittest", "-f"] + ["tests." + m for m in PRESENT]
IGNORE = shutil.ignore_patterns("__pycache__", ".git", "sealed")

# (file, exact text, replacement, label)
M = [
 ("core/plan.py", "    if len(kept) >= allowed:\n        return OVER_BUDGET\n", "",
  "1 the over budget check removed"),
 ("core/plan.py",
  '    if not any(e["menu_id"] == menu_id and e["slots"] == slots for e in eligible):\n        return NOT_ELIGIBLE\n',
  "", "2 a choice not in the eligible list is kept"),
 ("core/plan.py",
  "    if any(not isinstance(v, str) or v not in values.get(k, ()) for k, v in slots.items()):\n"
  "        return SLOT_NOT_IN_FLAGS\n",
  "", "3 the slot value check removed"),
 ("core/plan.py", '        runs.append(dict(first, slot=1, chosen_by="rule", reason=RULE_REASON))\n',
  "        pass\n", "4 the top issue is not forced into slot 1"),
 ("core/wave.py", "    figure = _figure_conflicts(usable)\n", "    figure = []\n",
  "5 a figure conflict is not reported and hold is False"),
 ("core/wave.py", '"usable": status in USABLE,', '"usable": status in USABLE + ("failed",),',
  "6 a failed run is treated as usable"),
 ("core/wave.py", "            used = 0\n            try:\n                with gauge_lock:\n",
  "            decision_log.append_entry(request='worker', agent=AGENT, entry_type='Routing',\n"
  "                                      human_decision='n/a', item_ref=parent_run_id,\n"
  "                                      recommendation='worker row', evidence='worker row',\n"
  "                                      path=project_dir / 'data' / 'decision_log.csv',\n"
  "                                      project_dir=project_dir)\n"
  "            used = 0\n            try:\n                with gauge_lock:\n",
  "7 the worker job writes a Decision Log row"),
 ("core/wave.py", '        return _attempt(role, retry, status=getattr(result, "status", "failed") or "failed",\n',
  '        raise WaveError("a run crashed or never started")\n'
  '        return _attempt(role, retry, status=getattr(result, "status", "failed") or "failed",\n',
  "8 one crashed or unstarted run aborts the wave"),
 ("core/pack_v2.py", "    unmatched = sorted(found - allowed_numbers(ctx))\n", "    unmatched = []\n",
  "9 the provenance check removed"),
 ("core/pack_v2.py", '''f"Result: {r['result']}.", r["caveat"]]''',
  '''f"Result: {'worked' if r['result'] == 'moved' else r['result']}.", r["caveat"]]''',
  "10 the follow-up line says worked for moved"),
 ("core/pack_run.py", '    if record["join"]["hold"] and not incident.hold_released(pack_run_id, project_dir):\n', "    if False:\n",
  "11 submit ignores the figure hold"),
 ("core/router_v2.py", "    if approved != fingerprint(project_dir):\n", "    if False:\n",
  "12 the routing fingerprint gate removed"),
]


def copy_project(dest):
    for d in COPY_DIRS:
        if (ROOT / d).is_dir():
            shutil.copytree(ROOT / d, dest / d, ignore=IGNORE)
    for f in COPY_FILES:
        if (ROOT / f).is_file():
            shutil.copy2(ROOT / f, dest / f)
    (dest / "tests").mkdir()
    files = SUPPORT_FILES + [m + ".py" for m in T37_MODULES]
    for f in files:
        if (ROOT / "tests" / f).is_file():
            shutil.copy2(ROOT / "tests" / f, dest / "tests" / f)
    for d in TEST_DIRS:
        if (ROOT / "tests" / d).is_dir():
            shutil.copytree(ROOT / "tests" / d, dest / "tests" / d, ignore=IGNORE)
    for w in SNAPSHOT_WEEKS:
        if (ROOT / "snapshots" / w).is_dir():
            shutil.copytree(ROOT / "snapshots" / w, dest / "snapshots" / w, ignore=IGNORE)


def _clear_read_only(func, path, _exc):
    import os
    import stat
    os.chmod(path, stat.S_IWRITE)
    func(path)


def remove(path):
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_clear_read_only)
    else:
        shutil.rmtree(path, onerror=_clear_read_only)


def run_fault(rel, old, new):
    """Returns ("error"|"caught"|"timeout"|"missed", detail)."""
    tmp = Path(tempfile.mkdtemp(prefix="t37_mut_"))
    try:
        copy_project(tmp)
        target = tmp / rel
        if not target.is_file():
            return "error", f"{rel} does not exist yet"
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
            tail = [ln for ln in (r.stderr or "").splitlines() if ln.startswith(("FAIL:", "ERROR:"))][:1]
            return "caught", "assertion or error, exit " + str(r.returncode) + (f" ({tail[0]})" if tail else "")
        return "missed", "all tests passed"
    finally:
        try:
            remove(tmp)
        except OSError:
            pass


def baseline():
    """The unfaulted copy must pass, or "caught" would mean nothing."""
    tmp = Path(tempfile.mkdtemp(prefix="t37_mut_base_"))
    try:
        copy_project(tmp)
        try:
            r = subprocess.run(CMD, cwd=tmp, capture_output=True, text=True, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            return False, "the unfaulted copy timed out"
        lines = (r.stderr or "").strip().splitlines()
        first = next((i for i, ln in enumerate(lines) if ln.startswith(("ERROR:", "FAIL:"))), None)
        return r.returncode == 0, (lines[first:first + 14] if first is not None else lines[-3:]) or ["no output"]
    finally:
        try:
            remove(tmp)
        except OSError:
            pass


def main(argv):
    missing = [m for m in T37_MODULES if m not in PRESENT]
    if missing:
        print("NOT YET ON DISK, not run:", ", ".join(missing))
    ok, tail = baseline()
    print("BASELINE (no fault):", "all pass" if ok else f"FAILS - {tail}", flush=True)
    if not ok:
        print("Stopped: a fault can only be called caught if the unfaulted copy passes.")
        sys.exit(2)
    wanted = {int(a) for a in argv if a.isdigit()}
    chosen = [m for m in M if not wanted or int(m[3].split()[0]) in wanted]
    caught = timeouts = 0
    rows = []
    for rel, old, new, label in chosen:
        status, detail = run_fault(rel, old, new)
        caught += status == "caught"
        timeouts += status == "timeout"
        tag = {"caught": "CAUGHT ", "timeout": "TIMEOUT", "missed": "MISSED ", "error": "ERROR  "}[status]
        print(f"{tag} {label}  [{rel}]  {detail}", flush=True)
        rows.append(status)
    print(f"{caught} of {len(chosen)} deliberate faults caught by an assertion or error; "
          f"{timeouts} caught only by timeout (counted separately); "
          f"{rows.count('missed')} missed; {rows.count('error')} could not be applied")
    sys.exit(0 if caught == len(chosen) else 1)


if __name__ == "__main__":
    main(sys.argv[1:])
