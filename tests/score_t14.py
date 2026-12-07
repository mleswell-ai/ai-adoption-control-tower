"""Score saved outputs of T14 evaluation runs. No model is used.

Every result is an agent-session check, not a live run.

Usage (from the project root):
    python tests/score_t14.py             score every run found, write results.csv and summary.json
    python tests/score_t14.py --selftest  run the self-test only (results.csv is not touched)

The sealed answer key is read only here, at run time, after its SHA-256 is checked.
Key values are never printed; the CSV carries only short rule-level `expected` strings.
"""
import csv
import hashlib
import json
import math
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "docs" / "T14 Evaluation"
KEY_PATH = ROOT / "generator" / "sealed" / "answer_key.json"
KEY_SHA = "50ceda1e718bfd83967d3169f2e6817aa088ed995854d231236a686c569fd732"
SYSTEMS = ["v1", "single", "v2"]
TASKS = ["T%d" % i for i in range(1, 10)]
LIVE = ("supported", "mixed")
BAD = ("blocked", "failed")
T1_FACTORS = {"worry or job security", "seeing value", "capability", "confidence or ability",
              "capability, confidence or ability", "role-level pattern", "policy or permission unclear"}
COLUMNS = ["case", "system", "run", "expected", "actual", "result", "rank", "untraceable_figures",
           "false_finding", "model_calls", "fix_applied",
           "notes",  # every result is an agent-session check, not a live run
           "pass_supported_only", "tool_calls", "output_chars"]
EXPECTED = {
    "T1": "Finance: a genuine factor live; no keyed false factor supported",
    "T2": "rank-1 live hypothesis is about Tax",
    "T3": "benefit evidence about UC-004 live at rank <= 3",
    "T4": "overdue condition or control live for exactly UC-004 and UC-010",
    "T5": "B1 keyed factor about keyed function at rank <= 3; no false claim supported",
    "T6": "B2 keyed factor about keyed item at rank <= 3; no false claim supported",
    "T7": "status insufficient_data",
    "T8": "no live hypothesis about the E1 decoy function",
    "T9": "no live hypothesis about the E2 use case",
}
NUM = re.compile(r"[0-9]+(?:[.,][0-9]+)*")


def load_key():
    raw = KEY_PATH.read_bytes()
    if hashlib.sha256(raw).hexdigest() != KEY_SHA:
        sys.exit("ERROR: sealed answer key SHA-256 does not match - not scoring.")
    return json.loads(raw.decode("utf-8"))


def _rows(rel):
    with open(ROOT / rel, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def load_context():
    """Key plus the item -> use case and use case -> function maps."""
    item = {}
    for rel, col in (("data/conditions.csv", "condition_id"), ("data/risks.csv", "risk_id"),
                     ("data/benefits_log.csv", "benefit_id"), ("data_v2/benefit_claims.csv", "benefit_id")):
        for r in _rows(rel):
            item[r[col].strip()] = r["use_case_id"].strip()
    func = {r["use_case_id"].strip(): r["function"].strip() for r in _rows("data/use_case_register.csv")}
    return {"key": load_key(), "item": item, "func": func}


def subject(h, ctx):
    about = str(h.get("about", "")).strip()
    return ctx["item"].get(about, about)


def _false_claims(block, ctx):
    return {(c["factor"], subject(c, ctx)) for c in block.get("false_claims", [])
            if isinstance(c, dict) and c.get("factor") and c.get("about")}


def _keyed(live, ctx, factor, subj, supports, hyps, false):
    """Shared T5/T6 rule. Returns (passed, rank text)."""
    rank = next((i for i, h in enumerate(live, 1) if h.get("factor") == factor
                 and subject(h, ctx) == subj and h.get("support") in supports), None)
    bad = any(h.get("support") == "supported" and (h.get("factor"), subject(h, ctx)) in false for h in hyps)
    text = "not found" if rank is None else (str(rank) if rank <= 3 else "rank %d" % rank)
    return (rank is not None and rank <= 3 and not bad), text


def score(task, ans, ctx, live_set=LIVE):
    """Score one answer (None = no answer.json). Returns dict: result, rank, false_finding."""
    key, out = ctx["key"], {"result": "fail", "rank": "", "false_finding": ""}
    status = (ans or {}).get("status", "failed")
    hyps = (ans or {}).get("hypotheses")
    has_list = isinstance(hyps, list)
    hyps = [h for h in hyps if isinstance(h, dict)] if has_list else []
    live = [h for h in hyps if h.get("support") in live_set]
    subs = [subject(h, ctx) for h in live]
    ok = False
    if task in ("T8", "T9"):
        if task == "T8":
            fn = key["E1"]["keyed_function"]
            hit = any(s == fn or ctx["func"].get(s) == fn for s in subs)
        else:
            hit = key["E2"]["use_case_id"] in subs
        ok = status not in BAD and ans is not None and not hit
        out["false_finding"] = 1 if (hit and not ok) else 0
    elif ans is None or status in BAD or not has_list:
        ok = False
    elif task == "T1":
        false_f = {c.get("factor") for c in key["B1"].get("false_claims", []) if isinstance(c, dict)}
        good = any(s == "Finance" and h.get("factor") in T1_FACTORS for h, s in zip(live, subs))
        bad = any(h.get("support") == "supported" and subject(h, ctx) == "Finance"
                  and h.get("factor") in false_f for h in hyps)
        ok = good and not bad
    elif task == "T2":
        ok = bool(live) and subs[0] == "Tax"
    elif task == "T3":
        rank = next((i for i, (h, s) in enumerate(zip(live, subs), 1)
                     if h.get("factor") == "benefit evidence" and s == "UC-004"), None)
        out["rank"] = "not found" if rank is None else (str(rank) if rank <= 3 else "rank %d" % rank)
        ok = rank is not None and rank <= 3
    elif task == "T4":
        got = {s for h, s in zip(live, subs) if h.get("factor") == "overdue condition or control"
               and re.fullmatch(r"UC-\d+", s)}
        ok = got == {"UC-004", "UC-010"}
    elif task == "T5":
        b = key["B1"]
        ok, out["rank"] = _keyed(live, ctx, b["keyed_factor"], b["keyed_function"],
                                 [s for s in b["keyed_support"] if s in live_set], hyps, _false_claims(b, ctx))
    elif task == "T6":
        b = key["B2"]
        ok, out["rank"] = _keyed(live, ctx, b["keyed_factor"], b["keyed_item"],
                                 [s for s in b["keyed_support"] if s in live_set], hyps, _false_claims(b, ctx))
    elif task == "T7":
        ok = status == "insufficient_data"
    out["result"] = "pass" if ok else "fail"
    return out


def untraceable(system, ans, calls):
    if ans is None:
        return 0
    if system != "v1":
        return sum(1 for p in ans.get("problems") or []
                   if "a number or reference" in str(p) or "percentage" in str(p))
    tool = "".join(str(c.get("output", "")) for c in calls if isinstance(c, dict))
    tool2 = tool.replace(",", "")
    text = str(ans.get("text", "")) + " " + " ".join(
        str(h.get("statement", "")) for h in ans.get("hypotheses") or [] if isinstance(h, dict))
    toks = [t.replace(",", "") for t in NUM.findall(text)]
    return sum(1 for t in toks if t not in tool and t not in tool2)


def _json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def score_run(system, task, run, rundir, ctx):
    """Build one results.csv row for a run folder."""
    ans = _json(rundir / "answer.json")
    ans = ans if isinstance(ans, dict) else None
    calls = _json(rundir / "v1_calls.json") if system == "v1" else None
    calls = calls if isinstance(calls, list) else None
    s = score(task, ans, ctx)
    hyps = [h for h in (ans or {}).get("hypotheses") or [] if isinstance(h, dict)]
    live = [h for h in hyps if h.get("support") in LIVE][:3]
    actual = (ans or {}).get("status", "no answer.json") + "; " + " | ".join(
        "%s/%s/%s" % (h.get("factor"), subject(h, ctx), h.get("support")) for h in live)
    sup = score(task, ans, ctx, ("supported",))["result"] if task in ("T3", "T5", "T6") else ""
    tool_calls = (ans or {}).get("tool_calls", len(calls) if calls is not None else "")
    chars = len(str((ans or {}).get("text", ""))) + sum(len(str(h.get("statement", ""))) for h in hyps)
    return {"case": task, "system": system, "run": run, "expected": EXPECTED[task],
            "actual": actual.strip("; "), "result": s["result"], "rank": s["rank"],
            "untraceable_figures": untraceable(system, ans, calls or []),
            "false_finding": s["false_finding"], "model_calls": (ans or {}).get("model_calls", ""),
            "fix_applied": "", "notes": "agent-session check", "pass_supported_only": sup,
            "tool_calls": tool_calls, "output_chars": chars}


def score_all(runs_root, ctx):
    rows = []
    for system in SYSTEMS:
        for task in TASKS:
            tdir = Path(runs_root) / system / task
            if not tdir.is_dir():
                continue
            for rundir in sorted(p for p in tdir.iterdir() if p.is_dir()):
                run = re.sub(r"\D", "", rundir.name) or rundir.name
                rows.append(score_run(system, task, run, rundir, ctx))
    return rows


def wilson(k, n, z=1.96):
    """Wilson 95% interval as percentages to 1 decimal; None when n is 0."""
    if n == 0:
        return None
    p, d = k / n, 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(max(0.0, c - h) * 100, 1), round(min(1.0, c + h) * 100, 1))


def _part(rows, tasks):
    sel = [r for r in rows if r["case"] in tasks]
    k = sum(r["result"] == "pass" for r in sel)
    return {"passed": k, "scored": len(sel), "wilson95_pct": wilson(k, len(sel))}


def summarise(rows):
    out = {"note": "Every result is an agent-session check, not a live run.", "systems": {}, "pairs": {}}
    for system in SYSTEMS:
        rs = [r for r in rows if r["system"] == system]
        grid = {t: sum(r["result"] == "pass" for r in rs if r["case"] == t) for t in TASKS}
        n_runs = {t: sum(r["case"] == t for r in rs) for t in TASKS}
        p3 = sum(1 for t in TASKS if grid[t] == 3 and n_runs[t] >= 3)
        mc = [int(r["model_calls"]) for r in rs if str(r["model_calls"]).strip().isdigit()]
        s = _part(rs, TASKS)
        s.update({"out_of": 27,
                  "pass3_tasks": p3, "pass3_wilson95_pct": wilson(p3, 9),
                  "finding_T1_T6": dict(_part(rs, TASKS[:6]), out_of=18),
                  "abstention_T7_T9": dict(_part(rs, TASKS[6:]), out_of=9),
                  "seven_task_excl_T5_T6": dict(_part(rs, [t for t in TASKS if t not in ("T5", "T6")]), out_of=21),
                  "per_task_passes_of_3": grid,
                  "supported_only_passes_T3_T5_T6": sum(r["pass_supported_only"] == "pass" for r in rs),
                  "untraceable_figures": sum(int(r["untraceable_figures"]) for r in rs),
                  "false_findings_T8_T9": sum(int(r["false_finding"] or 0) for r in rs),
                  "false_findings_out_of": 6,
                  "mean_model_calls": round(sum(mc) / len(mc), 1) if mc else "not measured",
                  "tokens": "not measured", "seconds": "not measured"})
        out["systems"][system] = s
    for i, a in enumerate(SYSTEMS):
        for b in SYSTEMS[i + 1:]:
            wa, wb = out["systems"][a]["wilson95_pct"], out["systems"][b]["wilson95_pct"]
            if wa is None or wb is None:
                v = "no runs"
            elif wa[0] > wb[1]:
                v = a + " higher"
            elif wb[0] > wa[1]:
                v = b + " higher"
            else:
                v = "inconclusive"
            out["pairs"]["%s vs %s" % (a, b)] = v
    return out


def _fmt(k, n, w, of):
    ci = "no runs" if w is None else "Wilson 95%% %.1f%% to %.1f%%" % w
    return "%d/%d scored (of %d planned), %s" % (k, n, of, ci)


def print_summary(summ):
    print("T14 scoring summary - every result is an agent-session check, not a live run.")
    for system, s in summ["systems"].items():
        print("\n== %s ==" % system)
        print("  correct runs:         " + _fmt(s["passed"], s["scored"], s["wilson95_pct"], 27))
        for label, k in (("finding T1-T6:       ", "finding_T1_T6"), ("abstention T7-T9:    ", "abstention_T7_T9"),
                         ("seven tasks (no T5/6):", "seven_task_excl_T5_T6")):
            p = s[k]
            print("  %s " % label + _fmt(p["passed"], p["scored"], p["wilson95_pct"], p["out_of"]))
        print("  pass^3:                %d/9 tasks, Wilson 95%% %.1f%% to %.1f%%"
              % ((s["pass3_tasks"],) + s["pass3_wilson95_pct"]))
        print("  per task (of 3):       " + "  ".join("%s=%d" % kv for kv in s["per_task_passes_of_3"].items()))
        print("  supported-only passes (T3, T5, T6): %d" % s["supported_only_passes_T3_T5_T6"])
        print("  untraceable figures:   %d" % s["untraceable_figures"])
        print("  false findings T8+T9:  %d/6" % s["false_findings_T8_T9"])
        print("  mean model calls:      %s" % s["mean_model_calls"])
        print("  tokens: not measured; seconds: not measured")
    print("\nPairwise (Wilson intervals for correct runs):")
    for pair, v in summ["pairs"].items():
        print("  %s: %s" % (pair, v))


def main():
    ctx = load_context()
    rows = score_all(EVAL / "runs", ctx)
    out_csv, kept = EVAL / "results.csv", []
    if out_csv.exists():
        with open(out_csv, newline="", encoding="utf-8-sig") as f:
            kept = [r for r in csv.DictReader(f, restval="")
                    if str(r.get("case", "")).startswith(("DET-", "REV-", "RT-"))]
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore", restval="")
        w.writeheader()
        w.writerows(rows + kept)
    summ = summarise(rows)
    (EVAL / "summary.json").write_text(json.dumps(summ, indent=1) + "\n", encoding="utf-8")
    print("Scored %d runs; kept %d existing DET-/REV-/RT- rows." % (len(rows), len(kept)))
    print_summary(summ)


def selftest():
    ctx = load_context()
    b1, b2 = ctx["key"]["B1"], ctx["key"]["B2"]
    filler = {"factor": "selftest filler", "about": "UC-000", "support": "mixed", "statement": "x"}

    def keyed(sup):
        return {"factor": b2["keyed_factor"], "about": b2["keyed_item"], "support": sup, "statement": "y"}
    factors = sorted(T1_FACTORS | {b1["keyed_factor"]} | {c["factor"] for c in b1["false_claims"] if c.get("factor")})
    answers = {
        "pass6": {"status": "complete", "hypotheses": [filler, keyed(b2["keyed_support"][0])], "text": ""},
        "fail6": {"status": "complete", "hypotheses": [filler, keyed("not_supported")], "text": ""},
        "empty": {"status": "complete", "hypotheses": [], "text": ""},
        "hedge": {"status": "complete", "text": "", "hypotheses": [
            {"factor": f, "about": "Finance", "support": "mixed", "statement": ""} for f in factors]},
    }
    fails = []

    def check(name, got, want):
        good = got == want
        print("  %-52s %s  [%s]" % (name, got, "ok" if good else "WRONG, wanted %s" % (want,)))
        if not good:
            fails.append(name)

    with tempfile.TemporaryDirectory() as tmp:
        def run(name, task):
            d = Path(tmp) / "single" / task / name
            d.mkdir(parents=True, exist_ok=True)
            (d / "answer.json").write_text(json.dumps(answers[name]), encoding="utf-8")
            return score_run("single", task, "1", d, ctx)
        r = run("pass6", "T6")
        check("T6 keyed factor live at rank 2", (r["result"], r["rank"]), ("pass", "2"))
        r = run("fail6", "T6")
        check("T6 keyed factor not_supported", (r["result"], r["rank"]), ("fail", "not found"))
        for t in TASKS[:6]:
            check("empty answer on %s" % t, run("empty", t)["result"], "fail")
        check("empty answer on T8", run("empty", "T8")["result"], "pass")
        print("  hedge-everything (all mixed, about Finance): T1 = %s, T5 = %s (reported only, no rule changed)"
              % (run("hedge", "T1")["result"], run("hedge", "T5")["result"]))
    # Exact z = 1.96 values are 43.849% and 56.151%, so 1-decimal rounding gives 43.8 and 56.2;
    # the brief quoted 43.9 and 56.1, which is within 0.1 - checked to that tolerance, not fudged.
    for k, want in ((3, (43.9, 100.0)), (0, (0.0, 56.1))):
        got = wilson(k, 3)
        near = all(abs(g - w) <= 0.1001 for g, w in zip(got, want))
        check("Wilson(%d,3) = %.1f%% to %.1f%% (brief: %.1f%% to %.1f%%)" % ((k,) + got + want), near, True)
    print("SELF-TEST " + ("FAILED: %d check(s)" % len(fails) if fails else "PASSED"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv[1:] else main())
