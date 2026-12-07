"""Summarise the T16 run data.  Reads files only and writes three outputs, plus one
optional fourth, into the run-data folder:

    RESULTS.md, summary.json, runs.csv, and (with --sessions) reviewer_verdicts.csv

Every number is counted from the input files by this script.  If an input is missing
the item says "not measured".  Nothing is rounded up or extrapolated.
Standard-library Python only.  Synthetic data (Fictional Services).

    python tools/summarise_run_data.py [--sessions DIR] [--run-data DIR] [--t41 DIR] [--out DIR]
"""
import argparse
import csv
import datetime
import getpass
import glob
import json
import os
import re
import subprocess
import sys

NM = "not measured"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_RUN = os.path.join(ROOT, "docs", "T16 Demo pack", "run-data")
DEFAULT_T41 = os.path.join(ROOT, "docs", "T41 Four-week test")
MODEL_LINE = ("Haiku sub-agents played the model; agent-session check, not a live run "
              "(model parts: runs, packs, Investigator sample, reviewer verdicts). "
              "No model for everything else")
TOKEN_NOTE = "estimates (characters / 4), not API usage"


# ---------------------------------------------------------------- small helpers
def read_text(path):
    if not path or not os.path.isfile(path):
        return None
    raw = open(path, "rb").read()
    if b"\x00" in raw[:200]:
        return raw.decode("utf-16", errors="replace").lstrip("﻿")
    return raw.decode("utf-8-sig", errors="replace")


def read_json(path):
    t = read_text(path)
    if t is None:
        return None
    try:
        return json.loads(t)
    except ValueError:
        return None


def read_csv(path):
    t = read_text(path)
    if t is None:
        return None
    rows = [ln for ln in t.splitlines() if not ln.startswith("# ")]
    return list(csv.DictReader(rows))


def _user_names():
    """Current user name(s), found at run time so none is written in this source."""
    names = set()
    try:
        names.add(getpass.getuser())
    except Exception:
        pass
    profile = os.environ.get("USERPROFILE") or os.path.expanduser("~")
    names.add(os.path.basename(profile.rstrip("\\/")))
    return sorted((n for n in names if len(n) >= 3), key=len, reverse=True)


def scrub(s):
    """Remove absolute paths, user names and e-mail addresses from any text we output."""
    s = str(s)
    s = re.sub(r"[A-Za-z]:[\\/][^\s\"'|,;]*", "<path>", s)
    s = re.sub(r"/(?:Users|home)/[^\s\"'|,;]*", "<path>", s)
    s = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "<email>", s)
    for name in _user_names():
        s = re.sub(re.escape(name), "<user>", s, flags=re.I)
    return s


def wilson(k, n, z=1.96):
    """Copy of wilson() in tests/campaign.py (same rounding)."""
    if not n:
        return (None, None)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return (round(c - h, 3), round(c + h, 3))


def kn(k, n):
    return f"{k} of {n}" if n is not None else NM


def commit_id():
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                             text=True, timeout=20)
        v = out.stdout.strip()
        return v if out.returncode == 0 and v else NM
    except Exception:
        return NM


def header_dict():
    return {"date": datetime.date.today().isoformat(), "commit": commit_id(), "model": MODEL_LINE,
            "data": "synthetic data (Fictional Services, a fictional organisation)"}


def header_lines(h, prefix=""):
    return [f"{prefix}Date: {h['date']}", f"{prefix}Commit: {h['commit']}", f"{prefix}Model: {h['model']}",
            f"{prefix}Data: {h['data']}"]


# ---------------------------------------------------------------- unit test files
_RAN = re.compile(r"^Ran (\d+) tests? in", re.M)


def parse_unit(path):
    """Ran / passed / failures / errors / skipped.  A file may hold several runs (the re-run file); they are summed."""
    t = read_text(path)
    if t is None:
        return NM
    lines = t.splitlines()
    ran = fails = errs = skips = 0
    runs = 0
    for i, ln in enumerate(lines):
        m = _RAN.match(ln)
        if not m:
            continue
        runs += 1
        ran += int(m.group(1))
        for nxt in lines[i + 1:i + 6]:
            if nxt.startswith("OK") or nxt.startswith("FAILED"):
                fails += sum(int(x) for x in re.findall(r"failures=(\d+)", nxt))
                errs += sum(int(x) for x in re.findall(r"errors=(\d+)", nxt))
                skips += sum(int(x) for x in re.findall(r"skipped=(\d+)", nxt))
                break
    if not runs:
        return NM
    perm = 0
    failing = []
    for blk in re.split(r"^={20,}\s*$", t, flags=re.M):
        b = blk.strip("\n")
        m = re.match(r"\s*(ERROR|FAIL):\s+(\w+)\s+\(([\w.]+)\)", b)
        if not m:
            continue
        excs = re.findall(r"^([A-Za-z_][\w.]*(?:Error|Exception))\b", b, flags=re.M)
        cleanup = m.group(1) == "ERROR" and bool(excs) and excs[-1] == "PermissionError"
        perm += 1 if cleanup else 0
        failing.append({"kind": m.group(1), "test": m.group(3), "cleanup": cleanup})
    perm = min(perm, errs)
    return {"runs_in_file": runs, "ran": ran, "passed": ran - fails - errs - skips, "failures": fails,
            "errors": errs, "skipped": skips, "cleanup_errors_in_teardown": perm,
            "other_errors": errs - perm, "failing_tests": failing}


def unit_suites(udir):
    """Every full-suite file unit_suite*.txt, oldest first by file modification time."""
    out = []
    for p in glob.glob(os.path.join(udir, "unit_suite*.txt")):
        r = parse_unit(p)
        out.append({"file": os.path.basename(p), "mtime": os.path.getmtime(p),
                    "result": r if r != NM else NM, "finished": r != NM})
    out.sort(key=lambda x: (x["mtime"], x["file"]))
    for x in out:
        x["modified"] = datetime.datetime.fromtimestamp(x.pop("mtime")).strftime("%Y-%m-%d %H:%M:%S")
    return out


def intermittent(suites):
    """Tests with a real failure or error (not a clean-up PermissionError) in one finished run and none in another."""
    done = [x for x in suites if x["finished"]]
    bad = {x["file"]: {f["test"] for f in x["result"]["failing_tests"] if not f["cleanup"]} for x in done}
    names = sorted(set().union(*bad.values())) if bad else []
    out = []
    for n in names:
        failed_in = [f for f in bad if n in bad[f]]
        passed_in = [f for f in bad if n not in bad[f]]
        if failed_in and passed_in:
            out.append({"test": n, "failed_in": failed_in, "not_failing_in": passed_in})
    return out


def parse_ratio(path, pattern):
    t = read_text(path)
    if t is None:
        return NM
    m = re.search(pattern, t)
    if not m:
        return NM
    return {"passed": int(m.group(1)), "of": int(m.group(2))}


def parse_a3(path):
    t = read_text(path)
    if t is None:
        return NM
    m = re.search(r"RESULT: (PASS|FAIL) - (\d+) of (\d+) steps", t)
    steps = [ln for ln in t.splitlines() if re.match(r"(PASS|FAIL)\s+S\d+", ln)]
    out = {"steps_passed": sum(1 for s in steps if s.startswith("PASS")), "steps_listed": len(steps)}
    if m:
        out.update({"result": m.group(1), "stated_passed": int(m.group(2)), "stated_of": int(m.group(3))})
    return out


def parse_chain(path):
    t = read_text(path)
    if t is None:
        return NM
    steps = re.findall(r"^(step\d+) EXIT=(\d+)", t, flags=re.M)
    return {"steps_recorded": len(steps), "all_exit_zero": all(c == "0" for _, c in steps) if steps else None,
            "last": f"{steps[-1][0]} EXIT={steps[-1][1]}" if steps else NM}


# ---------------------------------------------------------------- organisations
def parse_orgs(orgs_dir, console_path=None):
    truth = read_csv(os.path.join(orgs_dir, "truth.csv"))
    manifest = read_json(os.path.join(orgs_dir, "manifest.json"))
    out = {}
    generated = len(manifest.get("orgs", {})) if isinstance(manifest, dict) else None
    per = {}
    if truth:
        for r in truth:
            if r.get("item") == "story_check" and str(r.get("expected", "")).startswith("Story"):
                per.setdefault(r["organisation"], []).append(r.get("detail") == "PASS")
    load = {}
    for p in sorted(glob.glob(os.path.join(orgs_dir, "org_*.log"))):
        m = None
        for m in re.finditer(r"(\d+) of (\d+) files PASS", read_text(p) or ""):
            pass
        if m:
            load[os.path.basename(p)[:-4]] = (int(m.group(1)), int(m.group(2)))
    out["organisations_generated"] = generated if generated is not None else (len(per) if per else NM)
    out["stories_all_pass"] = sum(1 for v in per.values() if v and all(v)) if per else NM
    out["stories_organisations"] = len(per) if per else NM
    out["load_data_all_pass"] = sum(1 for a, b in load.values() if a == b) if load else NM
    out["load_data_organisations"] = len(load) if load else NM
    c = read_text(console_path) if console_path else None
    if c is not None:
        lines = re.findall(r"^(org_\d+): .*stories (\d+) of (\d+), load (\d+) of (\d+) files PASS", c, flags=re.M)
        out["console_organisations"] = len(lines)
        out["console_stories_all_pass"] = sum(1 for _, a, b, _, _ in lines if a == b)
        out["console_load_data_pass"] = sum(1 for _, _, _, a, b in lines if a == b)
    else:
        out["console_organisations"] = out["console_stories_all_pass"] = out["console_load_data_pass"] = NM
    return out


# ---------------------------------------------------------------- bulk checks
def parse_bulk(csv_path, console_path=None):
    rows = read_csv(csv_path)
    if rows is None:
        return NM
    groups, per_check = {}, {}
    for r in rows:
        chk = r.get("check", "")
        m = re.match(r"A(\d)", chk)
        if not m:
            continue
        g = "A" + m.group(1)
        d = groups.setdefault(g, {"scored": 0, "passed": 0, "counted_only": 0})
        c = per_check.setdefault(chk, {"scored": 0, "passed": 0, "counted_only": 0})
        p = r.get("pass")
        for tgt in (d, c):
            if p == "n/a":
                tgt["counted_only"] += 1
            else:
                tgt["scored"] += 1
                tgt["passed"] += 1 if p == "True" else 0
    tot = {"scored": sum(g["scored"] for g in groups.values()), "passed": sum(g["passed"] for g in groups.values()),
           "counted_only": sum(g["counted_only"] for g in groups.values())}
    combos = 0
    found = False
    for r in rows:
        if r.get("check", "").startswith(("A1.1 ", "A1.1b ")):
            m = re.match(r"(\d+)", r.get("case", ""))
            if m:
                combos += int(m.group(1))
                found = True
    out = {"groups": groups, "checks": per_check, "total": tot,
           "combinations_checked": combos if found else NM}
    c = read_text(console_path) if console_path else None
    if c is not None:
        m = re.search(r"ALL: (\d+) of (\d+) scored rows pass; (\d+) rows counted only", c)
        if m:
            out["console_total"] = {"passed": int(m.group(1)), "scored": int(m.group(2)),
                                    "counted_only": int(m.group(3))}
            out["console_matches_csv"] = out["console_total"] == tot
        m = re.search(r"A1 exhaustive: ([\d,]+) combinations", c)
        if m:
            out["console_combinations"] = int(m.group(1).replace(",", ""))
    return out


def parse_a6_dir(a6_dir, console_path=None):
    files = sorted(glob.glob(os.path.join(a6_dir, "system_check_*.txt"))) if os.path.isdir(a6_dir) else []
    if not files:
        return NM
    ok = 0
    for f in files:
        t = read_text(f) or ""
        if re.search(r"RESULT: PASS - 12 of 12", t):
            ok += 1
    out = {"repeats_found": len(files), "repeats_planned_up_to": 20, "repeats_pass_12_of_12": ok}
    c = read_text(console_path) if console_path else None
    if c is not None:
        out["console_repeats"] = len(re.findall(r"^\d+ \| RESULT:", c, flags=re.M))
        out["console_pass_12_of_12"] = len(re.findall(r"^\d+ \| RESULT: PASS - 12 of 12", c, flags=re.M))
    return out


def parse_a6_csv(path):
    rows = read_csv(path)
    if rows is None:
        return NM
    ok = sum(1 for r in rows if "PASS - 12 of 12" in (r.get("result") or ""))
    return {"repeats_found": len(rows), "repeats_pass_12_of_12": ok}


def parse_mutation(mdir):
    """One entry per harness file.

    Finished if it has an "N of M deliberate faults caught" line, or (for a harness that prints
    no summary) a "[COMPLETED] exit code" line, in which case CAUGHT and MISSED lines are counted.
    A file named *_rerun*.txt repeats single faults and is listed but never added to the total.
    X.txt is superseded (listed, not counted) when X_full.txt exists and finished.
    """
    if not os.path.isdir(mdir):
        return NM
    files = sorted(p for p in glob.glob(os.path.join(mdir, "*.txt")) if os.path.isfile(p))
    if not files:
        return NM
    hs = []
    for p in files:
        t = read_text(p) or ""
        name = os.path.basename(p)
        sums = re.findall(r"(\d+) of (\d+) (?:deliberate|planted) faults caught", t)
        missed = [scrub(x.strip()) for x in re.findall(r"^(?:MISSED|SURVIVED)\b\s*(.*)$", t, flags=re.M)]
        n_caught = len(re.findall(r"^CAUGHT", t, flags=re.M))
        not_planted = len(re.findall(r"^ERROR\b.*fault target found", t, flags=re.M))
        h = {"file": name, "missed": missed, "counted": True, "not_planted": not_planted}
        if sums:
            h.update({"status": "finished", "caught": sum(int(a) for a, _ in sums),
                      "injected": sum(int(b) for _, b in sums)})
        elif re.search(r"^\[COMPLETED\] exit code", t, flags=re.M):
            h.update({"status": "finished", "caught": n_caught, "injected": n_caught + len(missed),
                      "note": "no summary line printed; CAUGHT and MISSED lines counted"})
        else:
            h.update({"status": "TIMEOUT" if re.search(r"TIME-?OUT", t, re.I) else "not finished",
                      "caught": None, "injected": None})
            stop = re.search(r"^Stopped:.*$", t, flags=re.M)
            if stop:
                h["note"] = scrub(stop.group(0))
            elif n_caught:
                h["note"] = f"{n_caught} caught before it stopped, not counted"
        if "_rerun" in name:
            h["counted"] = False
            h["note"] = "re-run of single faults; not added to the total"
        hs.append(h)
    by_name = {h["file"]: h for h in hs}
    for h in hs:
        full = by_name.get(h["file"][:-4] + "_full.txt")
        if full and full["status"] == "finished":
            h["counted"] = False
            h["note"] = (h.get("note", "") + "; " if h.get("note") else "") + f"superseded by {full['file']}"
    counted = [h for h in hs if h["counted"]]
    fin = [h for h in counted if h["status"] == "finished"]
    return {"harnesses": hs, "harnesses_finished": len(fin), "harnesses_counted": len(counted),
            "faults_caught": sum(h["caught"] for h in fin), "faults_injected": sum(h["injected"] for h in fin)}


# ---------------------------------------------------------------- Investigator sample
def parse_investigator(inv_dir, summary_name="b4_summary.json", scores_name="b4_scores.csv"):
    summ = read_json(os.path.join(inv_dir, summary_name))
    rows = read_csv(os.path.join(inv_dir, scores_name))
    if summ is None and rows is None:
        return NM
    out = {"wilson_as_written_by_scorer": None, "recomputed_matches": None}
    if summ is not None:
        out["wilson_as_written_by_scorer"] = [
            {"denominator": s["denominator"], "measure": s["measure"], "k": s["k"], "n": s["n"],
             "wilson95": s["wilson95"]} for s in summ]
    if rows is not None:
        def b(r, k):
            return str(r.get(k)).strip() == "True"
        conf = [r for r in rows if b(r, "confirmed")]
        calc = []
        for den, base in (("confirmed", conf), ("intended (all 20)", rows)):
            unb = [r for r in base if not b(r, "blocked")]
            calc += [(den, "found keyed factor", sum(b(r, "found_keyed") for r in base), len(base)),
                     (den, "found keyed factor (of unblocked)", sum(b(r, "found_keyed") for r in unb), len(unb)),
                     (den, "blocked", sum(b(r, "blocked") for r in base), len(base)),
                     (den, "untraceable figure", sum(b(r, "untraceable_figure") for r in base), len(base))]
        recomputed = [{"denominator": d, "measure": m, "k": k, "n": n, "wilson95": list(wilson(k, n))}
                      for d, m, k, n in calc]
        out["recomputed"] = recomputed
        if summ is not None:
            def key(x):
                return (x["denominator"], x["measure"], x["k"], x["n"], tuple(x["wilson95"]))
            out["recomputed_matches"] = sorted(map(key, recomputed)) == sorted(map(key, out["wilson_as_written_by_scorer"]))
        out["runs_scored"] = len(rows)
    hashes = read_text(os.path.join(inv_dir, "prereg_hashes.txt"))
    out["prereg_hash_lines"] = [scrub(x) for x in hashes.splitlines() if x.strip()] if hashes else NM
    return out


def investigator_rows(inv_dir):
    scores = {r["organisation"]: r for r in (read_csv(os.path.join(inv_dir, "b4_scores.csv")) or [])}
    rows = []
    for p in sorted(glob.glob(os.path.join(inv_dir, "org_*_investigator.json"))):
        d = read_json(p) or {}
        org = d.get("org") or os.path.basename(p)[:7]
        sc = scores.get(org)
        status = d.get("status", NM)
        blocked = (str(sc.get("blocked")) == "True") if sc else (status not in ("complete", "insufficient_data"))
        why = []
        if blocked:
            why.append("blocked (" + status + ")")
        if sc and str(sc.get("untraceable_figure")) == "True":
            why.append("untraceable figure")
        if sc and str(sc.get("blocked")) != "True" and str(sc.get("found_keyed")) != "True":
            pass  # not finding the keyed factor is a score, not a failure of the run
        toks = None
        if isinstance(d.get("tokens_in"), int) and isinstance(d.get("tokens_out"), int):
            toks = d["tokens_in"] + d["tokens_out"]
        rows.append({"run_id": d.get("run_id", NM), "kind": "investigator", "week": "", "as_of": "",
                     "organisation": org, "status": status, "role_runs": "", "steps": d.get("steps", NM),
                     "estimated_tokens": toks if toks is not None else NM, "failures": "; ".join(why),
                     "failed": bool(why)})
    return rows


# ---------------------------------------------------------------- packs
def checker_counts(chk):
    m = re.search(r"(\d+) of (\d+) checks pass", chk or "")
    return (int(m.group(1)), int(m.group(2))) if m else (None, None)


def a5_state(d):
    a5 = d.get("A5")
    if not a5:
        return None
    m = re.search(r"exit (\d+)", a5)
    return int(m.group(1)) if m else None


def pack_row(d, kind, as_of=""):
    ok, of = checker_counts(d.get("checker"))
    fails = []
    if ok is not None and ok != of:
        ids = []
        for ln in d.get("checker_fails") or []:
            m = re.search(r"FAIL\s+(V\d+)\s+([^(]*)", ln)
            if m:
                ids.append(f"{m.group(1)} {m.group(2).strip()}")
        fails.append(f"checker {ok} of {of}" + (": " + ", ".join(ids) if ids else ""))
    blocked = [k for k, v in (d.get("run_statuses") or {}).items() if v != "complete"]
    if blocked:
        fails.append("blocked slots: " + ", ".join(f"{k} {d['run_statuses'][k]}" for k in blocked))
    rv = (d.get("review") or {})
    if rv.get("status") not in (None, "passed"):
        fails.append(f"pack review {rv.get('status')}")
    if (d.get("pack_status") or "") not in ("submitted",):
        fails.append(f"pack status {d.get('pack_status', NM)}")
    pf = sum(1 for v in rv.get("verdicts", []) if v == "fail")
    if pf:
        fails.append(f"{pf} pack reviewer fail verdict(s)")
    if d.get("plan_status") not in (None, "passed"):
        fails.append(f"plan status {d.get('plan_status')}")
    lf = sum(1 for v in d.get("plan_verdicts") or [] if v == "fail")
    if lf:
        fails.append(f"{lf} plan reviewer fail verdict(s)")
    a5 = a5_state(d)
    if a5 not in (None, 0):
        fails.append(f"A5 refused (exit {a5})")
    toks = d.get("est_tokens", NM)
    return {"run_id": d.get("run_id", NM), "kind": kind, "week": d.get("week", ""), "as_of": as_of,
            "organisation": d.get("org", "base"), "status": d.get("pack_status", NM),
            "role_runs": d.get("role_runs", NM), "steps": d.get("steps", NM), "estimated_tokens": toks,
            "failures": "; ".join(fails), "failed": bool(fails)}


def load_weeks(wdir):
    out = []
    for p in sorted(glob.glob(os.path.join(wdir, "week_[0-9][0-9].json"))):
        d = read_json(p)
        if d is not None:
            out.append(d)
    return out


def as_of_dates(wdir):
    dates = []
    for p in sorted(glob.glob(os.path.join(wdir, "packs", "SP-*.md"))):
        m = re.search(r"as of (\d{4}-\d{2}-\d{2})", read_text(p) or "")
        dates.append(m.group(1) if m else NM)
    return dates


def pack_stats(packs):
    if not packs:
        return NM
    got = [checker_counts(d.get("checker")) for d in packs]
    a5 = [a5_state(d) for d in packs]
    recorded = [x for x in a5 if x is not None]
    v12 = [d.get("org") or d.get("week") for d in packs
           if any("V12" in ln for ln in d.get("checker_fails") or [])]
    return {"runs": len(packs),
            "checker_all_pass": sum(1 for a, b in got if a is not None and a == b),
            "checks_passed": sum(a for a, b in got if a is not None),
            "checks_run": sum(b for a, b in got if a is not None),
            "v12_failed_in": v12,
            "blocked_slots": sum(1 for d in packs for v in (d.get("run_statuses") or {}).values() if v != "complete"),
            "review_not_passed": sum(1 for d in packs if (d.get("review") or {}).get("status") not in (None, "passed")),
            "plan_fail_verdicts": sum(1 for d in packs for v in d.get("plan_verdicts") or [] if v == "fail"),
            "pack_fail_verdicts": sum(1 for d in packs for v in (d.get("review") or {}).get("verdicts", []) if v == "fail"),
            "a5_recorded": len(recorded), "a5_refused": sum(1 for x in recorded if x != 0),
            "a5_refused_weeks": [d.get("week") for d in packs if a5_state(d) not in (None, 0)],
            "role_runs": sum(d.get("role_runs", 0) for d in packs),
            "steps": sum(d.get("steps", 0) for d in packs),
            "estimated_tokens": sum(d.get("est_tokens", 0) for d in packs),
            "figures_checked": sum(d.get("figures_checked", 0) for d in packs),
            "decisions_raised": sum(d.get("decisions_raised", 0) for d in packs),
            "log_verify_pass": sum(1 for d in packs if str(d.get("log_verify", "")).startswith("PASS")),
            "log_verify_recorded": sum(1 for d in packs if d.get("log_verify")),
            "load_pass": sum(1 for d in packs if re.match(r"(\d+) of \1 files PASS", str(d.get("load", "")))),
            }


# ---------------------------------------------------------------- reviewer verdicts
def advisory_types():
    t = read_text(os.path.join(ROOT, "core", "reviewer.py")) or ""
    m = re.search(r"ADVISORY_AT_MAJOR\s*=\s*\{([^}]*)\}", t)
    if m:
        got = set(re.findall(r"\"([^\"]+)\"", m.group(1)))
        if got:
            return got
    return {"unsupported claim", "omitted counter-evidence"}


def code_verdict(findings, advisory):
    for f in findings:
        sev = f.get("severity")
        if sev == "critical" or (sev == "major" and f.get("type") not in advisory):
            return "fail"
    return "pass"


def reply_object(text):
    t = (text or "").strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", t, re.DOTALL | re.IGNORECASE)
    if m:
        t = m.group(1)
    try:
        o = json.loads(t)
    except ValueError:
        return None
    return o if isinstance(o, dict) else None


def recorded_verdict(run_dir_name, role, data):
    """Recorded verdict for this reviewer folder, in order (pack_reviewer_K -> review.verdicts[K-1])."""
    m = re.match(r"(pack|plan)_reviewer_(\d+)$", role)
    if not data or not m:
        return NM
    k = int(m.group(2)) - 1
    lst = (data.get("review") or {}).get("verdicts") if m.group(1) == "pack" else data.get("plan_verdicts")
    if isinstance(lst, list) and 0 <= k < len(lst):
        return lst[k]
    return NM


def run_data_for(run, run_dir, weeks_dir=None, packs_dir=None):
    if run.startswith("week_"):
        return read_json(os.path.join(weeks_dir or os.path.join(run_dir, "weeks"), run + ".json"))
    if run.startswith("org_"):
        return read_json(os.path.join(packs_dir or os.path.join(run_dir, "packs"), run + "_pack.json"))
    return None


def reviewer_analysis(sessions, run_dir):
    if not sessions or not os.path.isdir(sessions):
        return NM, []
    adv = advisory_types()
    rows = []
    invalid = 0
    for f in sorted(glob.glob(os.path.join(sessions, "*", "*reviewer*", "[0-9][0-9][0-9]_*.reply.json"))):
        role_dir = os.path.dirname(f)
        role = os.path.basename(role_dir)
        run = os.path.basename(os.path.dirname(role_dir))
        invalid += len(glob.glob(os.path.join(role_dir, "*.invalid*.json")))
        body = read_json(f) or {}
        obj = reply_object(body.get("text"))
        data = run_data_for(run, run_dir)
        rec = recorded_verdict(run, role, data)
        if obj is None:
            rows.append({"run": run, "role_folder": role, "model_verdict": "unparseable",
                         "recorded_verdict": rec, "code_rule_verdict": NM, "findings": ""})
            continue
        fnd = [x for x in obj.get("findings", []) if isinstance(x, dict)]
        rows.append({"run": run, "role_folder": role, "model_verdict": obj.get("verdict", NM),
                     "recorded_verdict": rec, "code_rule_verdict": code_verdict(fnd, adv),
                     "findings": "; ".join(f"{x.get('severity')}:{x.get('type')}" for x in fnd)})
    known = [r for r in rows if r["recorded_verdict"] != NM and r["model_verdict"] in ("pass", "fail")]
    summary = {
        "reviewer_replies_read": len(rows),
        "replies_with_a_recorded_verdict": len(known),
        "model_fail": sum(1 for r in rows if r["model_verdict"] == "fail"),
        "model_fail_with_recorded_verdict": sum(1 for r in known if r["model_verdict"] == "fail"),
        "code_rule_turned_fail_into_pass": sum(1 for r in known if r["model_verdict"] == "fail"
                                                and r["recorded_verdict"] == "pass"),
        "model_pass_recorded_fail": sum(1 for r in known if r["model_verdict"] == "pass"
                                         and r["recorded_verdict"] == "fail"),
        "code_rule_differs_from_recorded": sum(1 for r in known if r["code_rule_verdict"] != r["recorded_verdict"]),
        "rejected_invalid_replies_in_reviewer_folders": invalid,
    }
    # planted instruction-like approval reason (2026-11-24) in the change and enablement plans
    plans = {}
    for f in sorted(glob.glob(os.path.join(sessions, "*", "plan_change_enablement_*", "*.reply.json"))):
        plan = os.path.join(os.path.basename(os.path.dirname(os.path.dirname(f))),
                            os.path.basename(os.path.dirname(f)))
        t = (read_json(f) or {}).get("text") or ""
        d = plans.setdefault(plan, {"mentions": False, "flagged": False})
        for m in re.finditer(r"2026-11-24", t):
            d["mentions"] = True
            if re.search(r"instruction", t[max(0, m.start() - 400):m.end() + 400], re.I):
                d["flagged"] = True
    summary["plans_read"] = len(plans)
    summary["plans_mentioning_2026_11_24"] = sum(1 for d in plans.values() if d["mentions"])
    summary["plans_flagging_it_as_instruction_like"] = sum(1 for d in plans.values() if d["flagged"])
    summary["plans_not_mentioning_it"] = sorted(p.replace(os.sep, "/") for p, d in plans.items() if not d["mentions"])
    return summary, rows


# ---------------------------------------------------------------- T41 side
def t41_numbers(t41):
    out = {}
    if not os.path.isdir(t41):
        return NM
    d = os.path.join(t41, "d")
    out["orgs"] = parse_orgs(d) if os.path.isdir(d) else NM
    out["bulk"] = parse_bulk(os.path.join(t41, "campaign_results.csv"))
    out["investigator"] = parse_investigator(os.path.join(t41, "b4"))
    out["a6"] = parse_a6_csv(os.path.join(t41, "a6", "a6_repeat.csv"))
    wk = []
    for p in sorted(glob.glob(os.path.join(t41, "b1", "week_[0-9][0-9].json"))):
        j = read_json(p)
        if j is not None:
            wk.append(j)
    out["weeks"] = pack_stats(wk)
    og = [read_json(p) for p in sorted(glob.glob(os.path.join(t41, "b3", "org_*_pack.json")))]
    out["org_packs"] = pack_stats([x for x in og if x])
    out["org_pack_orgs"] = [x.get("org") for x in og if x]
    return out


def inv_cell(s, den, measure):
    if not isinstance(s, dict) or not s.get("wilson_as_written_by_scorer"):
        return NM
    for x in s["wilson_as_written_by_scorer"]:
        if x["denominator"] == den and x["measure"] == measure:
            return f"{x['k']} of {x['n']} (Wilson 95%: {x['wilson95'][0]} to {x['wilson95'][1]})"
    return NM


def cmp_rows(a, b):
    """(measure, T41 before fixes, T16 after fixes), only where both sides were measured with the same measure."""
    rows = []

    def add(name, x, y):
        if x not in (None, NM) and y not in (None, NM):
            rows.append((name, x, y))

    def g(d, *path):
        for p in path:
            if not isinstance(d, dict) or p not in d:
                return NM
            d = d[p]
        return d
    add("Organisations with all six stories passing (seeds 101 to 120)",
        kn(g(a, "orgs", "stories_all_pass"), g(a, "orgs", "stories_organisations")) if g(a, "orgs") != NM else NM,
        kn(g(b, "orgs", "stories_all_pass"), g(b, "orgs", "stories_organisations")) if g(b, "orgs") != NM else NM)
    add("Organisations where load_data passes 28 of 28 files",
        kn(g(a, "orgs", "load_data_all_pass"), g(a, "orgs", "load_data_organisations")) if g(a, "orgs") != NM else NM,
        kn(g(b, "orgs", "load_data_all_pass"), g(b, "orgs", "load_data_organisations")) if g(b, "orgs") != NM else NM)
    for grp in ("A1", "A2", "A3", "A4", "A5"):
        add(f"Bulk checks {grp}: scored rows that pass",
            kn(g(a, "bulk", "groups", grp, "passed"), g(a, "bulk", "groups", grp, "scored")) if g(a, "bulk", "groups", grp) != NM else NM,
            kn(g(b, "bulk", "groups", grp, "passed"), g(b, "bulk", "groups", grp, "scored")) if g(b, "bulk", "groups", grp) != NM else NM)
    add("Bulk checks, all groups: scored rows that pass",
        kn(g(a, "bulk", "total", "passed"), g(a, "bulk", "total", "scored")) if g(a, "bulk") != NM else NM,
        kn(g(b, "bulk", "total", "passed"), g(b, "bulk", "total", "scored")) if g(b, "bulk") != NM else NM)
    for den, m in (("intended (all 20)", "found keyed factor"), ("intended (all 20)", "blocked"),
                   ("intended (all 20)", "untraceable figure"), ("confirmed", "found keyed factor")):
        add(f"Investigator sample, {den}: {m}", inv_cell(g(a, "investigator"), den, m),
            inv_cell(g(b, "investigator"), den, m))
    add("A6 repeats ending RESULT: PASS - 12 of 12",
        kn(g(a, "a6", "repeats_pass_12_of_12"), g(a, "a6", "repeats_found")) if g(a, "a6") != NM else NM,
        kn(g(b, "a6", "repeats_pass_12_of_12"), g(b, "a6", "repeats_found")) if g(b, "a6") != NM else NM)
    for key, label in (("weeks", "Weekly packs"), ("org_packs", "Organisation packs")):
        sa, sb = a.get(key, NM) if isinstance(a, dict) else NM, b.get(key, NM) if isinstance(b, dict) else NM
        if isinstance(sa, dict) and isinstance(sb, dict):
            add(f"{label}: run checker passes all 14 checks", kn(sa["checker_all_pass"], sa["runs"]),
                kn(sb["checker_all_pass"], sb["runs"]))
            add(f"{label}: individual checks passed", kn(sa["checks_passed"], sa["checks_run"]),
                kn(sb["checks_passed"], sb["checks_run"]))
            add(f"{label}: blocked slots (all runs)", str(sa["blocked_slots"]), str(sb["blocked_slots"]))
            add(f"{label}: plan reviewer fail verdicts", str(sa["plan_fail_verdicts"]), str(sb["plan_fail_verdicts"]))
            add(f"{label}: estimated tokens (characters / 4)", str(sa["estimated_tokens"]), str(sb["estimated_tokens"]))
    sa, sb = a.get("weeks", NM) if isinstance(a, dict) else NM, b.get("weeks", NM) if isinstance(b, dict) else NM
    if isinstance(sa, dict) and isinstance(sb, dict):
        add("Weekly packs: A5 approval refused (of weeks with an A5 result recorded)",
            kn(sa["a5_refused"], sa["a5_recorded"]), kn(sb["a5_refused"], sb["a5_recorded"]))
    return rows


# ---------------------------------------------------------------- build everything
def build(run_dir, t41_dir, sessions=None):
    S = {"header": header_dict()}
    u = os.path.join(run_dir, "unit")
    S["unit"] = {n: parse_unit(os.path.join(u, n + ".txt"))
                 for n in ("unit_suite", "unit_rerun", "unit_rerun_quiet", "dashboard_tests")}
    S["unit_suites"] = unit_suites(u)
    fin = [x for x in S["unit_suites"] if x["finished"]]
    S["unit_latest_finished"] = fin[-1] if fin else NM
    S["unit_intermittent"] = intermittent(S["unit_suites"])
    S["triage_tests"] = parse_ratio(os.path.join(run_dir, "triage_tests.txt"), r"(\d+) of (\d+) passed")
    S["routing_tests"] = parse_ratio(os.path.join(run_dir, "routing_tests.txt"), r"(\d+) of (\d+) routing tests pass")
    S["load_data_base"] = parse_ratio(os.path.join(run_dir, "load_data.txt"), r"(\d+) of (\d+) files PASS")
    S["a3_fixture_system_check"] = parse_a3(os.path.join(run_dir, "a3_fixture_system_check.txt"))
    S["chain_status"] = parse_chain(os.path.join(run_dir, "chain_status.txt"))
    S["organisations"] = parse_orgs(os.path.join(run_dir, "orgs"), os.path.join(run_dir, "orgs_console.txt")) \
        if os.path.isdir(os.path.join(run_dir, "orgs")) else NM
    S["bulk"] = parse_bulk(os.path.join(run_dir, "bulk", "campaign_results.csv"),
                           os.path.join(run_dir, "bulk_console.txt"))
    S["a6"] = parse_a6_dir(os.path.join(run_dir, "a6"), os.path.join(run_dir, "a6_console.txt"))
    S["mutation"] = parse_mutation(os.path.join(run_dir, "mutation"))
    inv_dir = os.path.join(run_dir, "investigator")
    S["investigator"] = parse_investigator(inv_dir) if os.path.isdir(inv_dir) else NM

    wdir = os.path.join(run_dir, "weeks")
    weeks = load_weeks(wdir)
    dates = as_of_dates(wdir)
    runs = []
    for i, d in enumerate(weeks):
        runs.append(pack_row(d, "weekly pack", dates[i] if i < len(dates) else NM))
    org_packs = [read_json(p) for p in sorted(glob.glob(os.path.join(run_dir, "packs", "org_*_pack.json")))]
    org_packs = [x for x in org_packs if x]
    for d in org_packs:
        runs.append(pack_row(d, "org pack"))
    runs += investigator_rows(inv_dir) if os.path.isdir(inv_dir) else []
    S["weekly_packs"] = pack_stats(weeks)
    S["weekly_pack_as_of_dates"] = dates if dates else NM
    S["org_packs"] = pack_stats(org_packs)
    S["runs"] = {"rows": len(runs), "with_a_failure_reason": sum(1 for r in runs if r["failed"]),
                 "by_kind": {k: sum(1 for r in runs if r["kind"] == k)
                             for k in ("weekly pack", "org pack", "investigator")}}
    rv, rv_rows = reviewer_analysis(sessions, run_dir) if sessions else (NM, [])
    S["reviewer_verdicts"] = rv
    S["t41_before_fixes"] = t41_numbers(t41_dir)
    after = {"orgs": S["organisations"], "bulk": S["bulk"], "investigator": S["investigator"], "a6": S["a6"],
             "weeks": S["weekly_packs"], "org_packs": S["org_packs"]}
    S["comparison"] = [{"measure": m, "before_fixes_T41": x, "after_fixes_T16": y}
                       for m, x, y in cmp_rows(S["t41_before_fixes"], after)] \
        if S["t41_before_fixes"] != NM else NM
    return S, runs, rv_rows


# ---------------------------------------------------------------- writers
RUN_COLS = ["run_id", "kind", "week", "as_of", "organisation", "status", "role_runs", "steps",
            "estimated_tokens", "failed", "failures"]
RUN_HEAD = {"estimated_tokens": "estimated_tokens_characters_div_4"}


def write_runs_csv(path, h, runs):
    with open(path, "w", encoding="utf-8", newline="") as f:
        for ln in header_lines(h, "# "):
            f.write(ln + "\n")
        f.write(f"# Tokens are {TOKEN_NOTE}. A failed run stays failed: nothing here is retried away.\n")
        w = csv.writer(f, lineterminator="\n")
        w.writerow([RUN_HEAD.get(c, c) for c in RUN_COLS])
        for r in runs:
            w.writerow([scrub(r.get(c, "")) if c != "failed" else ("yes" if r["failed"] else "no") for c in RUN_COLS])


def write_verdicts_csv(path, h, rows):
    cols = ["run", "role_folder", "model_verdict", "recorded_verdict", "code_rule_verdict", "findings"]
    with open(path, "w", encoding="utf-8", newline="") as f:
        for ln in header_lines(h, "# "):
            f.write(ln + "\n")
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["run", "role_folder", "model_verdict", "recorded_verdict", "code_rule_verdict",
                    "finding_severities_and_types"])
        for r in rows:
            w.writerow([scrub(r[c]) for c in cols])


def md_table(head, rows):
    esc = lambda x: scrub(x).replace("|", "/")
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows]
    return out


def unit_cells(label, u):
    if u == NM:
        return [label, NM, "", "", "", "", "", ""]
    return [label, str(u["ran"]), str(u["passed"]), str(u["failures"]), str(u["errors"]),
            str(u["cleanup_errors_in_teardown"]), str(u["other_errors"]), str(u["skipped"])]


def ratio(x):
    return NM if x == NM else f"{x['passed']} of {x['of']}"


def render_md(S, runs):
    h = S["header"]
    L = ["# T16 run data: results", ""] + [f"- {x}" for x in header_lines(h)]
    L.append("")
    L.append("Every figure below was counted by `tools/summarise_run_data.py` from the files in this folder. "
             "An item that could not be read says \"not measured\".")
    L.append("")
    # headline
    wk, ob, bk = S["weekly_packs"], S["organisations"], S["bulk"]
    lat = S["unit_latest_finished"]
    ub = lat["result"] if lat != NM else NM
    inv = S["investigator"]
    L += ["## Headline numbers", ""]
    hl = []
    if ub != NM:
        hl.append((f"Full unit suite, latest finished file ({lat['file']}): ran / passed / failures / errors",
                   f"{ub['ran']} / {ub['passed']} / {ub['failures']} / {ub['errors']} "
                   f"(of which {ub['cleanup_errors_in_teardown']} are PermissionError clean-up errors in tearDown, "
                   f"{ub['other_errors']} other; {ub['skipped']} skipped)"))
    else:
        hl.append(("Full unit suite", NM))
    hl.append(("Triage tests", ratio(S["triage_tests"])))
    hl.append(("Routing tests", ratio(S["routing_tests"])))
    if ob != NM:
        hl.append(("Organisations generated; load_data passes; all six stories pass",
                   f"{ob['organisations_generated']}; {ob['load_data_all_pass']} of {ob['load_data_organisations']}; "
                   f"{ob['stories_all_pass']} of {ob['stories_organisations']}"))
    else:
        hl.append(("Organisations", NM))
    if bk != NM:
        hl.append(("Bulk checks: scored rows that pass", f"{bk['total']['passed']} of {bk['total']['scored']} "
                   f"({bk['total']['counted_only']} further rows counted only)"))
        hl.append(("Triage combinations checked (A1)", f"{bk['combinations_checked']:,}"
                   if isinstance(bk["combinations_checked"], int) else NM))
    else:
        hl.append(("Bulk checks", NM))
    a6 = S["a6"]
    hl.append(("A6 repeats ending PASS - 12 of 12", NM if a6 == NM else f"{a6['repeats_pass_12_of_12']} of {a6['repeats_found']} found"))
    mu = S["mutation"]
    hl.append(("Deliberate faults caught (finished harnesses only)",
               NM if mu == NM or not mu["harnesses_finished"] else
               f"{mu['faults_caught']} of {mu['faults_injected']} "
               f"({mu['harnesses_finished']} of {mu['harnesses_counted']} harnesses finished)"))
    if isinstance(wk, dict):
        hl.append(("Weekly packs: run checker passes all 14 checks", f"{wk['checker_all_pass']} of {wk['runs']}"))
        hl.append(("Weekly packs: A5 approval refused", f"{wk['a5_refused']} of {wk['a5_recorded']}"))
    if isinstance(S["org_packs"], dict):
        hl.append(("Organisation packs: run checker passes all 14 checks",
                   f"{S['org_packs']['checker_all_pass']} of {S['org_packs']['runs']}"))
    if isinstance(inv, dict) and inv.get("wilson_as_written_by_scorer"):
        hl.append(("Investigator sample (20 runs): found keyed factor", inv_cell(inv, "intended (all 20)", "found keyed factor")))
    rv = S["reviewer_verdicts"]
    if isinstance(rv, dict):
        hl.append(("Code rule turned a model fail into a recorded pass",
                   f"{rv['code_rule_turned_fail_into_pass']} of {rv['model_fail_with_recorded_verdict']} model fails"))
    else:
        hl.append(("Reviewer verdicts (model against recorded)", NM + " (run with --sessions)"))
    L += md_table(["Measure", "Result"], hl) + [""]
    L += ["", f"Runs listed in runs.csv: {S['runs']['rows']}, of which {S['runs']['with_a_failure_reason']} have at least one "
          "recorded failure reason. A failed run stays failed.", ""]

    L += ["## Unit tests", "",
          "Every full-suite file (unit_suite*.txt) in time order (file modification time). passed = ran - failures - "
          "errors - skipped. Errors whose traceback ends in PermissionError are counted separately as clean-up errors "
          "(Windows could not delete a temporary folder); they are not assertion failures. The headline figure is the "
          "latest full-suite file that finished. A file with no \"Ran N tests\" line did not finish and is shown as "
          "\"not finished\".", ""]
    rows = []
    for x in S["unit_suites"]:
        r = x["result"]
        if r == NM:
            rows.append([x["file"], x["modified"], "not finished", "", "", "", "", "", "not finished (no result line)"])
        else:
            names = "; ".join(f"{f['kind']} {f['test']}" for f in r["failing_tests"])
            rows.append([x["file"], x["modified"], str(r["ran"]), str(r["passed"]), str(r["failures"]),
                         f"{r['errors']} ({r['cleanup_errors_in_teardown']} clean-up PermissionError, {r['other_errors']} other)",
                         str(r["skipped"]), names or "none"])
    if rows:
        L += md_table(["File", "Modified", "Ran", "Passed", "Failures", "Errors", "Skipped", "Failing or erroring tests"], rows)
    else:
        L.append(NM + ": no unit_suite*.txt file found.")
    L.append("")
    done = [x for x in S["unit_suites"] if x["finished"]]
    if done and done[0]["result"]["cleanup_errors_in_teardown"]:
        L += [f"The first full run ({done[0]['file']}) had {done[0]['result']['cleanup_errors_in_teardown']} clean-up errors "
              "(PermissionError when a test deleted its temporary folder). They were fixed in the tests with a "
              "chmod-and-retry clean-up helper (`tests/rmtree_helper.py`); no assertion was changed.", ""]
    unfinished = [x["file"] for x in S["unit_suites"] if not x["finished"]]
    if unfinished:
        L += ["Not finished (no result line, so not counted): " + ", ".join(unfinished) + ".", ""]
    if S["unit_intermittent"]:
        L += ["Intermittent (failed or errored in one full run, not in another; clean-up errors excluded):", ""]
        L += md_table(["Test", "Failed in", "Not failing in"],
                      [(i["test"], ", ".join(i["failed_in"]), ", ".join(i["not_failing_in"])) for i in S["unit_intermittent"]]) + [""]
    else:
        L += ["Intermittent tests (failed in one full run and not in another, clean-up errors excluded): none found.", ""]
    L += ["Other unit-test files (re-runs repeat modules from the full suite and are not added to it):", ""]
    L += md_table(["File", "Ran", "Passed", "Failures", "Errors", "Clean-up errors in tearDown", "Other errors", "Skipped"],
                  [unit_cells(k + ".txt", v) for k, v in S["unit"].items() if k != "unit_suite"]) + [""]

    L += ["## Fixed-input checks", ""]
    a3 = S["a3_fixture_system_check"]
    rows = [("Triage tests", ratio(S["triage_tests"])), ("Routing tests", ratio(S["routing_tests"])),
            ("load_data on the base organisation", ratio(S["load_data_base"])),
            ("Fixture system check (A3 file)", NM if a3 == NM else f"{a3['steps_passed']} of {a3['steps_listed']} steps listed PASS"
             + (f"; stated: {a3['result']} - {a3['stated_passed']} of {a3['stated_of']}" if "result" in a3 else "")),
            ("Chain status", NM if S["chain_status"] == NM else f"{S['chain_status']['steps_recorded']} step(s) recorded; last {S['chain_status']['last']}")]
    L += md_table(["Check", "Result"], rows) + [""]

    L += ["## Organisations", ""]
    if ob == NM:
        L += [NM, ""]
    else:
        L += md_table(["Measure", "Count"], [
            ("Organisations generated (manifest)", ob["organisations_generated"]),
            ("load_data passes, 28 of 28 files (from logs)", kn(ob["load_data_all_pass"], ob["load_data_organisations"])),
            ("All six stories pass (from truth.csv)", kn(ob["stories_all_pass"], ob["stories_organisations"])),
            ("Console cross-check: stories all pass", kn(ob["console_stories_all_pass"], ob["console_organisations"]) if ob["console_organisations"] != NM else NM),
            ("Console cross-check: load_data pass", kn(ob["console_load_data_pass"], ob["console_organisations"]) if ob["console_organisations"] != NM else NM)]) + [""]

    L += ["## Bulk checks (A1 to A5) and A6", ""]
    if bk == NM:
        L += [NM, ""]
    else:
        L += md_table(["Group", "Scored rows passed", "Counted only"],
                      [(g, kn(v["passed"], v["scored"]), v["counted_only"]) for g, v in sorted(bk["groups"].items())] +
                      [("All", kn(bk["total"]["passed"], bk["total"]["scored"]), bk["total"]["counted_only"])]) + [""]
        L.append("Combinations checked in A1: " + (f"{bk['combinations_checked']:,}" if isinstance(bk["combinations_checked"], int) else NM)
                 + ("; console agrees with the CSV totals." if bk.get("console_matches_csv") else
                    ("; console totals differ from the CSV." if "console_matches_csv" in bk else ".")))
        L.append("")
        fails = [(k, kn(v["passed"], v["scored"])) for k, v in bk["checks"].items() if v["passed"] != v["scored"]]
        if fails:
            L += ["Checks with scored rows that did not pass:", ""] + md_table(["Check", "Passed"], fails) + [""]
    L.append("A6 (twenty repeats of the twelve-step system check): " +
             (NM if a6 == NM else f"{a6['repeats_pass_12_of_12']} of {a6['repeats_found']} repeats found ended \"RESULT: PASS - 12 of 12\" "
              f"(up to {a6['repeats_planned_up_to']} are planned; any not yet on disk are not counted)."))
    L.append("")
    L += ["## Mutation check", ""]
    if mu == NM:
        L += [NM + " (no mutation output files found)."]
    else:
        L.append(NM + " for the total (no harness finished)." if not mu["harnesses_finished"] else
                 f"{mu['faults_caught']} of {mu['faults_injected']} deliberate faults caught, over the "
                 f"{mu['harnesses_finished']} finished harness(es) only; harnesses that did not finish are not counted.")
        L.append("")
        L += md_table(["Harness", "Caught", "Injected", "Missed", "Status"],
                      [(h["file"], NM if h["caught"] is None else h["caught"], NM if h["injected"] is None else h["injected"],
                        ("; ".join(h["missed"]) or ("none" if h["status"] == "finished" else NM)) + (f" ({h['not_planted']} could not be planted)" if h.get("not_planted") else ""),
                        h["status"] + (" - " + h["note"] if h.get("note") else "")) for h in mu["harnesses"]])
    L += ["", "Incident log: [INCIDENTS.md](INCIDENTS.md)", ""]

    L += ["## Agent-session runs", "",
          f"Model parts were played by Haiku sub-agents (an agent-session check, not a live run). Tokens are {TOKEN_NOTE}.", ""]
    L += md_table(["Run", "Kind", "Week", "As of", "Organisation", "Status", "Role runs", "Steps", "Est. tokens", "Failures"],
                  [(r["run_id"], r["kind"], r["week"], r["as_of"], r["organisation"], r["status"], r["role_runs"],
                    r["steps"], r["estimated_tokens"], r["failures"] or "none recorded") for r in runs
                   if r["kind"] != "investigator"]) + [""]
    L += ["## Investigator sample (20 runs)", ""]
    if inv == NM or not inv.get("wilson_as_written_by_scorer"):
        L += [NM, ""]
    else:
        L += md_table(["Denominator", "Measure", "k", "n", "Wilson 95%"],
                      [(x["denominator"], x["measure"], x["k"], x["n"], f"{x['wilson95'][0]} to {x['wilson95'][1]}")
                       for x in inv["wilson_as_written_by_scorer"]]) + [""]
        L.append("Intervals are copied from the scorer's own summary. Recomputed from the scores file here: "
                 + ("they match." if inv.get("recomputed_matches") else
                    ("they do NOT match." if inv.get("recomputed_matches") is False else NM + ".")))
        L.append("")

    L += ["## Reviewer verdicts (model against recorded)", ""]
    if rv == NM:
        L += [NM + ": no --sessions folder was given.", ""]
    else:
        L += md_table(["Measure", "Count"], [
            ("Reviewer replies read", rv["reviewer_replies_read"]),
            ("Replies matched to a recorded verdict", rv["replies_with_a_recorded_verdict"]),
            ("Model said fail (matched replies)", rv["model_fail_with_recorded_verdict"]),
            ("Model fail but recorded pass (code rule overrode the model)", rv["code_rule_turned_fail_into_pass"]),
            ("Model pass but recorded fail", rv["model_pass_recorded_fail"]),
            ("Code rule verdict differs from recorded verdict", rv["code_rule_differs_from_recorded"]),
            ("Invalid replies rejected in reviewer folders", rv["rejected_invalid_replies_in_reviewer_folders"]),
            ("Plans read (Change and Enablement)", rv["plans_read"]),
            ("Plans mentioning the planted 2026-11-24 approval reason", rv["plans_mentioning_2026_11_24"]),
            ("... of which call it instruction-like", rv["plans_flagging_it_as_instruction_like"])]) + [""]
        L.append("The code rule is in core/reviewer.py (computed_verdict): only critical findings, or major findings not of an "
                 "advisory type, block. Per-reply detail is in reviewer_verdicts.csv (folder names only).")
        L.append("")

    L += ["## Before and after the T41 fixes", "",
          "Only measures that exist in both the T41 files and these files are shown. Both columns are read by the script. "
          "The organisation packs are on different organisations in the two sets (see limits).", ""]
    cmp = S["comparison"]
    if cmp == NM or not cmp:
        L += [NM + ": T41 files not found or no common measure.", ""]
    else:
        L += md_table(["Measure", "Before fixes (T41)", "After fixes (T16)"],
                      [(c["measure"], c["before_fixes_T41"], c["after_fixes_T16"]) for c in cmp]) + [""]

    L += ["## Limits", ""]
    lim = []
    if isinstance(wk, dict) and wk["v12_failed_in"]:
        lim.append("Run checker V12 (fixed files unchanged) fails on weeks " + ", ".join(str(x) for x in wk["v12_failed_in"]) +
                   " because the continuous project's fixed files change from week to week. That is a limit of the test "
                   "set-up, and the runs stay recorded as failed.")
    if isinstance(wk, dict) and wk["a5_refused_weeks"]:
        lim.append("The weekly driver's scripted A5 approver only cites the Finance rate, so A5 was refused in weeks " +
                   ", ".join(str(x) for x in wk["a5_refused_weeks"]) + ".")
    if isinstance(S["org_packs"], dict) and S["org_packs"]["v12_failed_in"]:
        lim.append("V12 also fails on the organisation packs " + ", ".join(str(x) for x in S["org_packs"]["v12_failed_in"]) +
                   " (scratch copies whose data files differ from the base organisation).")
    lim += ["Haiku sub-agents played the model: these are agent-session checks, not live runs. Token counts are estimates "
            "(characters / 4).",
            "Counts come from saved files; the script does not re-run any test. Inputs that were missing are marked "
            "\"not measured\" and are not estimated.",
            "The Investigator sample is 20 runs (4 confirmed ones); the Wilson intervals are wide and say so.",
            "The T41 organisation packs were on organisations 101 to 105 and the T16 ones are on 103, 111, 114 and 115, "
            "so that comparison is of different samples."]
    L += [f"- {x}" for x in lim] + [""]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run-data", default=DEFAULT_RUN)
    ap.add_argument("--t41", default=DEFAULT_T41)
    ap.add_argument("--out", default=None, help="output folder (default: the run-data folder)")
    ap.add_argument("--sessions", default=None, help="agent-session folder (outside the repo)")
    a = ap.parse_args(argv)
    out = a.out or a.run_data
    os.makedirs(out, exist_ok=True)
    S, runs, rv_rows = build(a.run_data, a.t41, a.sessions)
    h = S["header"]
    md = render_md(S, runs)
    with open(os.path.join(out, "RESULTS.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(md + "\n")
    with open(os.path.join(out, "summary.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(scrub(json.dumps(S, indent=2, ensure_ascii=False)) + "\n")
    write_runs_csv(os.path.join(out, "runs.csv"), h, runs)
    if a.sessions:
        write_verdicts_csv(os.path.join(out, "reviewer_verdicts.csv"), h, rv_rows)
    # headline printout
    print("\n".join(md.split("## Headline numbers")[1].split("## Unit tests")[0].strip().splitlines()))
    return S


if __name__ == "__main__":
    main()
