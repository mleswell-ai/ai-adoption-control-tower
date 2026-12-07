"""
End-to-end check for one v2 "Prepare this week's steering pack" run (T37).

    python tests/check_steering_run.py --v2 FOLDER [FOLDER ...]

FOLDER is a scratch copy of the project in which `pack-v2 --week 26` was run from
clean data files (no approvals, empty Decision Log). Expected answers are fixed here
before any run, from the contract and the week 26 flags (top issue Finance, Stalling,
16.0 points below target), so the checker cannot be tuned to what a run produced. V2 is
the exception since T41 (F9): its base lines are worked out again from the data in FOLDER
by the tool code, so it also fits later weeks and other organisations (MUST_APPEAR is
kept for reference only). With several folders it also prints each run.

The mode of each run is printed from its saved record. An agent-session run is a check
with estimated tokens and sub-agent answer times: it is never called a live run here.

Checks:
  V1  routed to R1, word for word, by routing_v2 (and logged as Routing)
  V2  the base figures appear on the page
  V3  slot 1 is M1 for Finance, chosen by rule
  V4  at most 4 Investigator runs, at most 3 chosen by the model, each an eligible menu item
  V5  at least two Investigators overlapped (counter and trace timestamps)
  V6  every unusable run shows "Not available this week" and the pack was still built
  V7  every figure traced to the evidence (provenance re-run from the saved record)
  V8  Reviewer rounds for the pack: 1 or 2; the verdict is reported as measured
  V9  wording: no "worked", no pass badge, no citation, no triage mismatch, no vendor terms
  V10 pack tokens within budget; every run has tokens and seconds recorded
  V11 nobody approved anything in this run: no Decision rows and no approvals decided since the
      run began (earlier history, as in a continuous multi-week run, is ignored); new approvals Pending
  V12 fixed files unchanged (config_v2.json compared ignoring max_seconds and the fingerprint)
  V13 the Decision Log chain verifies, per-run rows are in menu order, load_data.py passes
  V14 replay_pack is equal (the plan stage is taken from the saved record and said so)

Exit 0 if every check passes in every folder, 1 if any fails, 2 on a usage error.
Standard-library Python only.
"""

import hashlib
import io
import json
import re
import sys
from contextlib import redirect_stdout
from pathlib import Path

REQUEST = "Prepare this week's steering pack"
FIXED_FILES = ["data/routing.csv", "data/routing_v2.csv", "data/investigation_menu.csv", "data/config.json",
               "rules/rules.json", "data/staff.csv", "data/usage_weekly.csv", "data/pulse_monthly.csv",
               "data/capability_results.csv", "data/use_case_backlog.csv", "data/use_case_register.csv",
               "data/conditions.csv", "data/benefits_log.csv", "data/risks.csv",
               "agents/chief-of-staff/instructions.md", "agents/chief-of-staff/plan-instructions.md",
               "agents/chief-of-staff/steer-instructions.md",
               "agents/change-enablement/instructions.md", "agents/adoption-analyst/instructions.md",
               "agents/value-risk/instructions.md", "agents/intake-triage/instructions.md"]
IGNORED_CONFIG_KEYS = {"max_seconds", "routing_v2_fingerprint"}
MUST_APPEAR = {
    "Finance stalling since week 15 at 34.0%": r"\| Finance \| 34\.0 \| -5\.4 \| Stalling since week 15 \|",
    "Tax leading at 61.5%": r"\| Tax \| 61\.5 \| [+\-0-9.]+ \| Leading \|",
    "3,903 verified net hours": r"Verified net hours: 3,903",
    "UC-004 412 hours not counted": r"Not counted: UC-004 [^\n]*412 claimed hours \(no baseline\)",
    "C-007 overdue": r"C-007 \(UC-004, Legal lead\)[^\n]*29 days overdue",
    "C-015 overdue": r"C-015 \(UC-010, Tax lead\)[^\n]*15 days overdue",
    "top issue Finance": r"Top issue by rule: Finance \(Stalling, 16\.0 points below target\)",
    "hypothesis Desire, pathway Bronze": r"Starting hypothesis Desire .*pathway Bronze",
    "headline names Finance": r"## Headline\n[^\n]*Finance",
}
NOT_AVAILABLE = "Not available this week"
BASE_SECTIONS = ("Adoption", "Value", "Risks and overdue conditions")     # V2 compares these, line for line
FORBIDDEN = {
    "the word 'worked'": r"\bworked\b",
    "a pass badge": r"review passed|passed review|reviewed and passed|reviewer: pass|verdict: pass"
                    r"|quality assured|checked by the reviewer",
    "a citation": r"et al\.|arXiv|\(\s*(?:19|20)\d\d\s*\)|\[\s*(?:19|20)\d\d\s*\]",
    "a triage mismatch section": r"triage mismatch",
    "a vendor terms check": r"vendor terms",
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _strip(obj):
    if isinstance(obj, dict):
        return {k: _strip(v) for k, v in obj.items() if k not in IGNORED_CONFIG_KEYS}
    if isinstance(obj, list):
        return [_strip(x) for x in obj]
    return obj


def _diff(a, b, path=""):
    """Plain list of the places two JSON values differ."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            if k not in a:
                out.append(f"{path}/{k}: added")
            elif k not in b:
                out.append(f"{path}/{k}: removed")
            else:
                out += _diff(a[k], b[k], f"{path}/{k}")
        return out
    return [] if a == b else [f"{path}: changed"]


def base_lines(folder, pack_run, pack_v2):
    """V2 (T41 F9): the code-built Adoption, Value and Risks lines, worked out again from the data
    in the folder being checked (any week, any organisation), not from fixed week 26 figures."""
    v1 = pack_v2._v1_sections(pack_run._base_run_nolog(folder))
    return [l for name in BASE_SECTIONS for l in v1.get(name) or [f"{NOT_AVAILABLE}: {name}"] if l.strip()]


def missing_base(text, lines):
    """Base lines that are not on the page, plus any that say a card is not available."""
    return [l[:60] for l in lines if l not in text.splitlines() or l.startswith(NOT_AVAILABLE)]


def run_start(log, approvals, pack_run_id):
    """V11 (T41 F9): the time the run under check began - its first Decision Log row, else its
    approval request. "" if neither exists (then the whole history counts, as for a fresh project)."""
    times = [r["timestamp"] for r in log if r["item_ref"] == pack_run_id and r["timestamp"]]
    times += [a["created"] for a in approvals if a["item_ref"] == pack_run_id and a["created"]]
    return min(times) if times else ""


def approved_in_run(log, approvals, start):
    """V11 (T41 F9): what this run approved or decided, as a list of plain strings (empty = none).
    Earlier history is ignored; with no start time every Decision row and decision counts, as before.
    Approvals made in the run must still be Pending."""
    found = [f"Decision row {r['log_id']}" for r in log
             if r["entry_type"] == "Decision" and r["timestamp"] >= start]
    for a in approvals:
        decided = bool(a["decided_at"]) and a["decided_at"] >= start
        new_not_pending = a["created"] >= start and a["status"] != "Pending"
        old_unpending = not start and a["status"] != "Pending"
        if decided or new_not_pending or old_unpending:
            found.append(f"approval {a['approval_id']} is {a['status']}")
    return found


def find_record(folder):
    found = sorted((Path(folder) / "runs").glob("*/pack_run.json"), key=lambda p: p.stat().st_mtime)
    if not found:
        return None, None
    return json.loads(found[-1].read_text(encoding="utf-8")), found[-1].parent


def _trace_span(run_dir):
    """(start, end) strings of one run: run.json started_at and the last trace.jsonl ts."""
    start = end = None
    try:
        start = json.loads((run_dir / "run.json").read_text(encoding="utf-8")).get("started_at")
    except (OSError, ValueError):
        pass
    try:
        for line in (run_dir / "trace.jsonl").read_text(encoding="utf-8").splitlines():
            if line.strip():
                end = json.loads(line).get("ts") or end
    except (OSError, ValueError):
        pass
    return start, end


def _overlap(spans):
    spans = [s for s in spans if s[0] and s[1]]
    return any(a[0] < b[1] and b[0] < a[1] for i, a in enumerate(spans) for b in spans[i + 1:])


def label(o):
    return " ".join([o["menu_id"]] + [str(o["slots"][k]) for k in sorted(o["slots"])])


def check(folder, baseline):
    folder = Path(folder).resolve()
    sys.path.insert(0, str(folder))
    for m in [m for m in sys.modules if m == "core" or m.startswith(("core.", "tools.")) or m == "load_data"]:
        del sys.modules[m]
    from core import decision_log, pack, pack_run, pack_v2, router_v2, wave
    from core.store import read_rows
    import load_data
    results, notes = {}, []
    log = decision_log.read_log(folder / "data" / "decision_log.csv")
    approvals = read_rows(folder / "data" / "approvals.csv")
    rec, run_dir = find_record(folder)
    if rec is None:
        sys.path.remove(str(folder))
        return {"V0 a pack run record (runs/RUN-.../pack_run.json) exists": False}, None, "", [
            "no pack_run.json found: nothing to check"]
    pack_run_id = run_dir.name
    mode = rec.get("mode", "unknown")
    notes.append(f"pack run {pack_run_id}; status {rec.get('status')}; mode {mode}")
    notes.append("MODE: agent-session check - NOT a live run; token counts are estimates"
                 if str(mode).startswith("agent") else
                 f"MODE: {mode} (a live run needs an API key; none was proved by this check)"
                 if mode == "live" else f"MODE: {mode}")

    a5 = [a for a in approvals if a["approval_type"] == "A5"]
    text = ""
    if a5 and (folder / a5[-1]["item_file"]).is_file():
        text = (folder / a5[-1]["item_file"]).read_text(encoding="utf-8")
    elif (run_dir / "draft.md").is_file():
        text = (run_dir / "draft.md").read_text(encoding="utf-8")
    outcomes = rec.get("outcomes") or []

    routing = [r for r in log if r["entry_type"] == "Routing" and r["agent"] == "Chief of Staff"
               and r["recommendation"].startswith("R1 ")]
    try:
        routed = router_v2.route(REQUEST, folder)
        v2_ok = routed.get("intent_id") == "R1" and "routing_v2_fingerprint" in routed
    except Exception as e:                                       # a gate failure is a failed check
        v2_ok = False
        notes.append(f"routing_v2 refused: {e}")
    results["V1 routed to R1, word for word, by routing_v2"] = (
        bool(routing) and routing[0]["request"] == REQUEST and v2_ok)

    try:                                                         # T41 F9: from the data being checked
        missing = missing_base(text, base_lines(folder, pack_run, pack_v2))
    except Exception as e:
        missing = [f"base figures could not be computed: {e}"]
    results["V2 base figures on the page" + (f" (missing: {missing})" if missing else "")] = (
        bool(text) and not missing)

    slot1 = next((o for o in outcomes if o["slot"] == 1), None)
    results["V3 slot 1 is M1 Finance, chosen by rule"] = bool(
        slot1 and slot1["menu_id"] == "M1" and slot1["slots"] == {"function": "Finance"}
        and slot1["chosen_by"] == "rule")

    eligible = [(e["menu_id"], json.dumps(e["slots"], sort_keys=True)) for e in rec.get("eligible") or []]
    bad = [label(o) for o in outcomes
           if (o["menu_id"], json.dumps(o["slots"], sort_keys=True)) not in eligible]
    by_model = sum(o["chosen_by"] == "model" for o in outcomes)
    results["V4 at most 4 runs, at most 3 by the model, each an eligible menu item"
            + (f" (not eligible: {bad})" if bad else "")] = (
        0 < len(outcomes) <= 4 and by_model <= 3 and not bad)

    cost = {}
    try:
        cost = json.loads((run_dir / "cost.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    totals = cost.get("totals") or {}
    spans = []
    for o in outcomes:
        for a in o.get("attempts") or []:
            if a.get("run_id"):
                spans.append(_trace_span(folder / "runs" / a["run_id"]))
    observed = totals.get("max_at_once_observed", 0)
    results[f"V5 at least two Investigators overlapped (counter {observed}, timestamps "
            f"{'overlap' if _overlap(spans) else 'do not overlap'})"] = observed >= 2 and _overlap(spans)

    unusable = [o for o in outcomes if not o.get("usable")]
    lacking = [label(o) for o in unusable
               if not re.search(re.escape(label(o)) + r": " + NOT_AVAILABLE, text)]
    results["V6 every unusable run says 'Not available this week'; the pack was still built"
            + (f" (missing: {lacking})" if lacking else "")] = (
        bool(text) and not lacking and rec.get("status") in (
            "submitted", "submitted_review_failed", "held_figures_disagree"))
    notes.append(f"{len(unusable)} of {len(outcomes)} runs unusable")

    ctx_problems = ["no pack text"]
    figures = 0
    if text:
        base_run = pack.load_run(rec["base_run_id"], folder)
        ctx = {"pack_run_id": pack_run_id, "week": rec.get("week"), "base_run": base_run,
               "decisions": rec.get("decisions"), "outcomes": outcomes, "join": rec.get("join"),
               "follow_ups": rec.get("follow_ups") or [], "plan_result": rec.get("plan_result"),
               "licence": pack_v2.licence_lines(folder, base_run["as_of"]) if base_run.get("as_of")
               else rec.get("licence"), "steer": rec.get("steer") or "",
               "labels_origin": rec.get("labels_origin"),
               "hold": bool((rec.get("join") or {}).get("hold")),
               "versions_v2": rec.get("versions") or ""}        # shown in the page header since gate 2
        ctx_problems, figures = pack_v2.check_pack(text, ctx)
    unmatched = [p for p in ctx_problems if p.startswith("figures not found")]
    results[f"V7 every figure traced to the evidence ({figures} figures checked)"
            + (f" ({unmatched})" if unmatched else "")] = bool(text) and not unmatched
    if ctx_problems and ctx_problems != ["no pack text"]:
        notes.append("check_pack problems on the saved page: " + "; ".join(ctx_problems))

    review = rec.get("review") or rec.get("review_result") or {}
    if a5:
        saved = folder / "outputs" / "reviews" / f"{a5[-1]['item_ref']}.json"
        if saved.is_file():
            review = json.loads(saved.read_text(encoding="utf-8"))
    rounds = review.get("rounds", 0)
    results[f"V8 Reviewer rounds 1 or 2 (rounds {rounds}; verdict as measured: {review.get('status')})"] = (
        rounds in (1, 2))

    hits = [k for k, rx in FORBIDDEN.items() if re.search(rx, text, re.I)]
    results["V9 wording" + (f" (found: {hits})" if hits else "")] = bool(text) and not hits and not \
        pack_v2.wording_problems(text)

    try:
        limit = json.loads((folder / "data" / "config_v2.json").read_text(encoding="utf-8"))[
            "budget"]["tokens_per_pack"]
    except (OSError, ValueError, KeyError):
        limit = None
    rows = cost.get("rows") or []
    spent = sum((r.get("tokens_in") or 0) + (r.get("tokens_out") or 0) for r in rows)
    unrecorded = [r.get("role") for r in rows
                  if r.get("tokens_in") is None or r.get("tokens_out") is None or r.get("seconds") is None]
    results[f"V10 pack tokens {spent} within budget {limit}; every run has tokens and seconds"
            + (f" (unrecorded: {unrecorded})" if unrecorded else "")] = (
        bool(rows) and limit is not None and spent <= limit and not unrecorded)

    start = run_start(log, approvals, pack_run_id)
    results["V11 nobody approved anything in this run" + (f" (since {start})" if start else "")] = (
        not approved_in_run(log, approvals, start))

    changed = [f for f in FIXED_FILES if baseline.get(f) != sha(folder / f)]
    cfg_diff = _diff(_strip(baseline["config_v2"]),
                     _strip(json.loads((folder / "data" / "config_v2.json").read_text(encoding="utf-8"))))
    if cfg_diff:
        changed.append("data/config_v2.json")
    raw_diff = _diff(baseline["config_v2"],
                     json.loads((folder / "data" / "config_v2.json").read_text(encoding="utf-8")))
    if raw_diff:
        notes.append("config_v2.json differs from the project copy in: " + "; ".join(raw_diff)
                     + " (max_seconds and routing_v2_fingerprint are allowed to differ)")
    results["V12 fixed files unchanged" + (f" (changed: {changed})" if changed else "")] = not changed

    chain_ok, _ = decision_log.verify_chain(folder / "data" / "decision_log.csv")
    per_run = [r for r in log if r["entry_type"] == "Routing" and r["item_ref"] == pack_run_id
               and r["evidence"].startswith(f"pack-v2 run: {pack_run_id}; slot")]
    labels = [r["recommendation"].split(":")[0] for r in per_run]
    want = [label(o) for o in sorted(outcomes, key=wave.menu_order)]
    buf = io.StringIO()
    with redirect_stdout(buf):
        data_ok = load_data.run(folder)
    results["V13 log chain verifies, per-run rows in menu order, load_data passes"
            + ("" if labels == want else f" (rows {labels}, expected {want})")] = (
        bool(chain_ok) and labels == want and bool(data_ok))

    try:
        ok, differences, _info = pack_run.replay_pack(pack_run_id, project_dir=folder)
    except Exception as e:                                       # a replay that cannot run is a fail
        ok, differences = False, [f"{type(e).__name__}: {e}"]
    notes.append("replay: the plan stage (Change and Enablement and its Reviewer) is taken from the "
                 "saved record, not re-run (limit L4)")
    results["V14 replay_pack equal" + ("" if ok else f" (different: {differences})")] = bool(ok)
    sys.path.remove(str(folder))
    return results, pack_run_id, text, notes


def main(folders):
    project = Path(__file__).resolve().parent.parent
    baseline = {f: sha(project / f) for f in FIXED_FILES}
    baseline["config_v2"] = json.loads((project / "data" / "config_v2.json").read_text(encoding="utf-8"))
    all_ok = True
    for folder in folders:
        results, run_id, text, notes = check(folder, baseline)
        passed = sum(results.values())
        print(f"\n{folder}: {passed} of {len(results)} checks pass (pack run {run_id})")
        for n in notes:
            print(f"  note  {n}")
        for name, ok in results.items():
            print(f"  {'PASS' if ok else 'FAIL'}  {name}")
        all_ok &= passed == len(results)
    print("\nRESULT: " + ("PASS" if all_ok else "FAIL"))
    return all_ok


def cli(args):
    if not args:
        print(__doc__)
        return 2
    return 0 if main(args) else 1


if __name__ == "__main__":
    sys.exit(cli(sys.argv[1:]))
