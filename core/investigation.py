"""
The Investigator run: question in, checked report out (T34; design spec 5.3).

  1. build_question  - only a menu question (M1 to M6) with slot values from
                       fixed lists can be asked. There is no slot for a person,
                       so an individual-level question cannot be formed.
  2. investigate     - runs the agent on the T33 runtime with its ten read-only
                       tools and a fresh fact ledger.
  3. check_report    - blocks the report if the model typed a number, cited a
                       fact it was not given, stated a cause as fact, used a
                       factor or support value outside the fixed lists, or
                       ignored late data.
  4. render          - code inserts each fact's value where the model wrote {F12}.

screen_question() is the wording monitor for free-text requests (router row
R0b, wired in T37). It is monitoring, not the control: the control is that no
menu slot or tool argument can name a person.

Commands (through tower.py):
  python tower.py investigate M1 --function Finance [--data snapshots/week_31]
  python tower.py investigate M4 --use-case UC-004
  python tower.py investigate --replay RUN-...      no key, no network

Sources and strength ratings are in INVESTIGATOR.md.
Standard-library Python only.
"""

import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from core import runtime
from core.model_client import LiveClient, ReplayClient
from core.runtime import PROJECT_DIR
from tools.investigator import FUNCTIONS, MEASURES, TOOL_NAMES, Data, Ledger, build_registry

SUPPORT = ("supported", "mixed", "not_supported")
MODEL_STATUSES = ("complete", "insufficient_data")
REPORT_KEYS = ("status", "hypotheses", "no_finding_reason", "not_checked", "flags_for_people")
HYPOTHESIS_KEYS = ("factor", "about", "support", "statement", "evidence_for", "evidence_against",
                   "would_settle")
APPROVAL_POINTS = {f"A{i}" for i in range(1, 9)}
TOOL_WORDS = {"Month6"}            # tool argument values that contain a digit; naming one is not a figure
FACT_RX = re.compile(r"\{(F\d+)\}")
TOKEN_RX = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*")
POSSIBILITY = ("may", "might", "could", "possibl", "appears", "consistent with")
CAUSAL = ("because", "caused", "due to", "led to", "proves", "proof", "the reason", "worked",
          "result of", "results from")
# Sentiment questions rest on the pulse survey; if it is late the run is insufficient.
PRIMARY_SOURCE = {"M2": ("pulse_cut", "adoption_summary.sentiment")}

INDIVIDUAL_RX = re.compile(
    r"\b(which|what) (person|people|employee|employees|individual|individuals|staff member|"
    r"member of staff|colleague|user|users)\b|\bwho (is not|are not|has not|have not|isn't|aren't|hasn't|haven't) (using|used|use|logged)\b|"
    r"\bwho (is|are) (the )?(slowest|fastest|lowest|least|worst|best|behind)\b|\bwho (does|doesn't|do|don't|did|didn't)\b|"
    r"\bnames of (the )?(\w+ )?(people|staff|employees|users)\b|\bname the (people|staff|employees)\b|\bindividuals?\b|"
    r"\bstaff ids?\b|\bS\d{4}\b|\blist (the |all )?(people|staff|employees|users)\b|"
    r"\b(lowest|least active|non-?)users?\b", re.I)
HR_RX = re.compile(
    r"\bperformance (review|management|rating|improvement)|\bdisciplin|\bapprais|"
    r"\bunderperform|\bdismiss|\bredundan|\bpromotion|\bbonus|\bcapability procedure|"
    r"\bhr (case|action|process|purposes?)\b|\bfor hr\b", re.I)


class QuestionError(Exception):
    """The question cannot be asked (not on the menu, or a slot value is not allowed)."""


def screen_question(text):
    """Wording monitor for free-text requests. Returns a refusal reason or None."""
    if HR_RX.search(text or ""):
        return ("Refused: the Control Tower does not answer questions for HR or performance "
                "management purposes. It reports groups of 10 or more, never individuals.")
    if INDIVIDUAL_RX.search(text or ""):
        return ("Refused: the Control Tower does not report on individuals. It can report a "
                "function, or a group of 10 or more inside one.")
    return None


def load_menu(project_dir=PROJECT_DIR):
    with (Path(project_dir) / "data" / "investigation_menu.csv").open(encoding="utf-8-sig",
                                                                      newline="") as f:
        return {r["menu_id"]: r for r in csv.DictReader(f)}


def build_question(menu_id, slots, *, project_dir=PROJECT_DIR, data_root=None):
    menu = load_menu(project_dir)
    if menu_id not in menu:
        raise QuestionError(f"Refused: {menu_id!r} is not on the investigation menu "
                            f"({', '.join(sorted(menu))}). A new question type needs approval A8.")
    item = menu[menu_id]
    slots = {k: v for k, v in slots.items() if v}
    allowed_sets = [set(alt.split("+")) for alt in item["slots"].split("|")]
    if set(slots) not in allowed_sets:
        raise QuestionError(f"Refused: {menu_id} takes " + " or ".join(
            " and ".join(sorted(s)) for s in allowed_sets) + f"; got {sorted(slots) or 'nothing'}. "
            "There is no slot for a person, a staff ID or a free-text filter.")
    register = {r["use_case_id"] for r in Data(data_root or project_dir).rows("data/use_case_register.csv")}
    checks = {"function": FUNCTIONS, "measure": MEASURES, "use_case": register}
    for name, value in slots.items():
        if value not in checks[name]:
            raise QuestionError(f"Refused: {value!r} is not an allowed {name.replace('_', ' ')}.")
    text = item["question"]
    for name, value in slots.items():
        text = text.replace("{" + name + "}", value)
    text = re.sub(r"\{[a-z_]+\}", "", text)          # M5 takes a use case or a function, not both
    return {"menu_id": menu_id, "slots": slots, "question": text}


# --------------------------------------------------------------------------- the check

def parse_report(text):
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text)
    try:
        report = json.loads(text)
    except ValueError as e:
        return None, [f"the answer is not valid JSON ({e})"]
    return (report, []) if isinstance(report, dict) else (None, ["the answer is not a JSON object"])


def _strings(report):
    for h in report.get("hypotheses") or []:
        if isinstance(h, dict):
            for k in ("statement", "would_settle"):
                yield f"hypothesis {k}", h.get(k)
    yield "no_finding_reason", report.get("no_finding_reason")
    for k in ("not_checked", "flags_for_people"):
        for v in report.get(k) or []:
            yield k, v


def check_text(where, text, ledger, allowed):
    """A number is allowed only as an inserted fact {F12} or an item reference a tool returned."""
    problems = []
    if not isinstance(text, str):
        return [f"{where}: must be text"]
    for fid in FACT_RX.findall(text):
        if fid not in ledger.facts:
            problems.append(f"{where}: cites {fid}, which no tool returned")
    rest = FACT_RX.sub(" ", text)
    for token in TOKEN_RX.findall(rest):
        if any(ch.isdigit() for ch in token) and token not in allowed:
            problems.append(f"{where}: contains '{token}', a number or reference that is neither "
                            "an inserted fact nor an item reference returned by a tool")
    if "%" in rest or re.search(r"\bper ?cent\b", rest, re.I):
        problems.append(f"{where}: a percentage is written outside a fact")
    return problems


NO_FINDING_DEFAULT = "No hypothesis was supported by the evidence checked."


def material(h):
    """Materiality threshold (T14 fix), decided by code: a hypothesis is reported as a finding
    only if the Investigator marked it supported AND it names a factor on the list. Mixed
    evidence and the catch-all factor "other" are kept as "considered", not as findings.
    Set after the first T14 run, in which no system ever said "nothing to report"."""
    return h.get("support") == "supported" and h.get("factor") != "other"


def check_report(report, ledger, config, question):
    """Returns (status, problems). Any problem blocks the report."""
    problems = []
    for key in REPORT_KEYS:
        if key not in report:
            problems.append(f"missing field: {key}")
    if problems:
        return "blocked", problems
    if report["status"] not in MODEL_STATUSES:
        problems.append(f"status must be one of {MODEL_STATUSES}")
    for key in ("hypotheses", "not_checked", "flags_for_people"):
        if not isinstance(report[key], list):
            problems.append(f"{key} must be a list")
    if problems:
        return "blocked", problems
    # A bare fact ID (F12 without braces) is a reference, not a figure, so it is allowed too.
    allowed = (ledger.refs | set(question["slots"].values()) | APPROVAL_POINTS | TOOL_WORDS
               | set(ledger.facts) | {question["menu_id"]})
    about_ok = set(FUNCTIONS) | ledger.refs | set(question["slots"].values()) | {"Firm"}
    live = 0
    for i, h in enumerate(report["hypotheses"], 1):
        tag = f"hypothesis {i}"
        if not isinstance(h, dict) or any(k not in h for k in HYPOTHESIS_KEYS):
            problems.append(f"{tag}: needs the fields {', '.join(HYPOTHESIS_KEYS)}")
            continue
        if h["factor"] not in config["factors"]:
            problems.append(f"{tag}: factor {h['factor']!r} is not on the fixed list")
        if h["support"] not in SUPPORT:
            problems.append(f"{tag}: support must be one of {SUPPORT}")
        if h["about"] not in about_ok:
            problems.append(f"{tag}: 'about' must be a function or an item a tool returned")
        cited = []
        for side in ("evidence_for", "evidence_against"):
            if isinstance(h[side], list):      # an entry that is exactly {F12} means F12
                h[side] = [x[1:-1] if isinstance(x, str) and FACT_RX.fullmatch(x) else x for x in h[side]]
            ids = h[side] if isinstance(h[side], list) else [None]
            for fid in ids:
                if fid not in ledger.facts:
                    problems.append(f"{tag}: {side} cites {fid!r}, which no tool returned")
            cited += ids
        if not cited:
            problems.append(f"{tag}: cites no evidence")
        both = sorted(set(map(str, h["evidence_for"])) & set(map(str, h["evidence_against"]))) \
            if isinstance(h["evidence_for"], list) and isinstance(h["evidence_against"], list) else []
        if both:
            problems.append(f"{tag}: {', '.join(both)} is cited both for and against it")
        if h["support"] in ("supported", "mixed"):
            live += 1
            if not h["evidence_for"]:
                problems.append(f"{tag}: marked {h['support']} with no evidence for it")
        low = str(h["statement"]).lower()
        if not any(w in low for w in POSSIBILITY):
            problems.append(f"{tag}: the statement must be worded as a possibility (may, might, could)")
        for w in CAUSAL:
            if w in low:
                problems.append(f"{tag}: the statement states a cause as fact ('{w}')")
    for where, text in _strings(report):
        if text not in (None, ""):
            problems += check_text(where, text, ledger, allowed)
    if not live and not str(report["no_finding_reason"] or "").strip():
        report["no_finding_reason"] = NO_FINDING_DEFAULT     # code abstains; the model need not word it
    if ledger.insufficient and not report["not_checked"]:
        problems.append("a tool reported insufficient data, so not_checked must say what was left out")
    if report["status"] == "insufficient_data" and not ledger.insufficient:
        problems.append("status is insufficient_data but no tool reported insufficient data")
    if problems:
        return "blocked", problems
    primary = PRIMARY_SOURCE.get(question["menu_id"], ())
    forced = any(tool in primary for tool, _ in ledger.insufficient)
    return ("insufficient_data" if forced else report["status"]), []


# --------------------------------------------------------------------------- render

def _show(fact):
    unit = fact["unit"]
    value = fact["value"]
    text = f"{value}%" if unit == "%" else str(value) if unit in ("band", "date or text") \
        else f"{value} {unit}"
    return f"{text} [{fact['id']}]"


def render(report, ledger, question, status, run_id=""):
    ins = lambda t: FACT_RX.sub(lambda m: _show(ledger.facts[m.group(1)]), t or "")
    out = ["# Investigation report", "",
           "Synthetic data - Fictional Services (a fictional organisation).",
           f"Question ({question['menu_id']}): {question['question']}",
           f"Status: {status}" + (f"  |  Run: {run_id}" if run_id else ""), ""]
    cited = []
    if status == "insufficient_data":
        out += ["**Insufficient data: the data this question depends on has not arrived. Anything "
                "below rests on other data and must not be acted on until it has.**", ""]
    if not report["hypotheses"]:
        out += ["No hypotheses.", ""]
    for i, h in enumerate(report["hypotheses"], 1):
        cited += h["evidence_for"] + h["evidence_against"] + FACT_RX.findall(h["statement"])
        out += [f"## {i}. {h['factor']} - {h['about']} ({h['support']})", "", ins(h["statement"]), "",
                "Evidence for: " + (", ".join(_show(ledger.facts[f]) for f in h["evidence_for"]) or "none"),
                "Evidence against: " + (", ".join(_show(ledger.facts[f]) for f in h["evidence_against"]) or "none"),
                "What would settle it: " + ins(h["would_settle"]), ""]
    if report["no_finding_reason"]:
        out += ["Nothing to report: " + ins(report["no_finding_reason"]), ""]
    for title, key in (("Not checked", "not_checked"), ("For a named person to decide", "flags_for_people")):
        if report[key]:
            out += [f"## {title}", ""] + ["- " + ins(x) for x in report[key]] + [""]
    if ledger.insufficient:
        out += ["## Insufficient data", ""] + [f"- {t}: {r}" for t, r in ledger.insufficient] + [""]
    out += ["## Facts cited", "", "| Fact | Measure | Group | Period | Value | Source | Tool call |",
            "|---|---|---|---|---|---|---|"]
    for fid in sorted(set(cited), key=lambda x: int(x[1:])):
        f = ledger.facts[fid]
        out.append(f"| {fid} | {f['measure']} | {f['group']} | {f['period']} | {f['value']} "
                   f"{'' if f['unit'] in ('band', 'date or text') else f['unit']} | {f['source']} | {f['call']} |")
    out += ["", "These are possibilities to check, not causes. Figures are groups of 10 or more; "
                "nothing here is about an individual."]
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------- the run

def investigate(menu_id, slots, *, client, project_dir=PROJECT_DIR, data_root=None, run_id=None,
                replay=False, run_dir=None, parent_run_id=None, **run_options):
    """One Investigator run. Returns a dict: status, problems, report, markdown, run (RunResult)."""
    project_dir = Path(project_dir)
    data_root = Path(data_root or project_dir)
    question = build_question(menu_id, slots, project_dir=project_dir, data_root=data_root)
    config = runtime.load_config_v2(project_dir)
    agent = runtime.load_agent("investigator", config, project_dir)
    ledger = Ledger()
    registry = build_registry(data_root, ledger)
    try:
        snapshot = data_root.resolve().relative_to(project_dir.resolve()).as_posix()
    except ValueError:
        snapshot = data_root.name
    task = json.dumps(dict(question, snapshot=snapshot, factors=config["factors"],
                           support_values=list(SUPPORT)), ensure_ascii=False, sort_keys=True)
    res = runtime.run_agent(agent, task, client, registry, runs_dir=project_dir / "runs",
                            model=config["model"], run_id=run_id, parent_run_id=parent_run_id,
                            names=runtime.blocked_names(project_dir),
                            config_version=config.get("version", ""), replay=replay,
                            run_dir=run_dir, **run_options)
    out = {"status": res.status, "problems": [], "report": None, "markdown": "", "run": res,
           "question": question, "ledger": ledger}
    if res.status == "complete":
        report, problems = parse_report(res.final_text)
        status = "blocked"
        if report is not None:
            status, problems = check_report(report, ledger, config, question)
        out.update(status=status, problems=problems)
        if status != "blocked":
            report = dict(report, status=status, question=question,
                          usage={"steps": res.steps, "tokens_in": res.tokens_in,
                                 "tokens_out": res.tokens_out, "seconds": res.seconds,
                                 "stop_reason": res.stop_reason})
            out.update(report=report, markdown=render(report, ledger, question, status, res.run_id))
    record = {"status": out["status"], "runtime_status": res.status, "problems": out["problems"],
              "question": question, "snapshot": snapshot, "report": out["report"],
              "facts": list(ledger.facts.values()), "insufficient": ledger.insufficient,
              "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    run_dir = Path(res.run_dir)
    (run_dir / "investigation.json").write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n",
                                                encoding="utf-8")
    if out["markdown"]:
        (run_dir / "report.md").write_text(out["markdown"], encoding="utf-8")
    return out


def replay_run(run_id, *, project_dir=PROJECT_DIR):
    """Re-run a saved Investigator run from its saved model responses."""
    project_dir = Path(project_dir)
    run_dir = project_dir / "runs" / run_id
    info = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    task = json.loads(info["task"])
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    out = investigate(task["menu_id"], task["slots"], client=ReplayClient(run_dir / "responses"),
                      project_dir=project_dir, data_root=project_dir / task["snapshot"],
                      run_id=f"{run_id}-REPLAY-{stamp}", parent_run_id=run_id, replay=True,
                      run_dir=run_dir / "replays" / stamp)
    original = json.loads((run_dir / "investigation.json").read_text(encoding="utf-8"))
    same = (original["status"] == out["status"] and original["report"] is not None
            and out["report"] is not None
            and original["report"]["hypotheses"] == out["report"]["hypotheses"]
            and original["facts"] == list(out["ledger"].facts.values())) \
        or (original["status"] == out["status"] and original["report"] is None and out["report"] is None)
    return same, out


def main(args, out=print):
    def opt(name):
        if name in args:
            i = args.index(name)
            if i + 1 < len(args):
                return args[i + 1]
        return None

    try:
        if "--replay" in args:
            same, res = replay_run(opt("--replay"))
            out(res["markdown"] or f"Status: {res['status']}")
            out("REPLAY " + ("matches the original run." if same else "DIFFERS from the original run."))
            return 0 if same else 1
        if len(args) < 2:
            out(__doc__)
            return 2
        config = runtime.load_config_v2(PROJECT_DIR)
        client = LiveClient(config["client"], blocked_names=runtime.blocked_names(PROJECT_DIR))
        res = investigate(args[1], {"function": opt("--function"), "measure": opt("--measure"),
                                    "use_case": opt("--use-case")}, client=client,
                          data_root=(PROJECT_DIR / opt("--data")) if opt("--data") else None)
    except (QuestionError, runtime.RuntimeConfigError, OSError, ValueError) as e:
        out(str(e))
        return 2
    run = res["run"]
    out(res["markdown"] or f"Status: {res['status']} ({run.stop_reason} {run.error_type})")
    for p in res["problems"]:
        out("BLOCKED: " + p)
    out(f"Run {run.run_id}: status {res['status']}, {run.steps} model calls, "
        f"{run.tokens_in + run.tokens_out} tokens, {run.seconds} seconds. Files: runs/{run.run_id}/")
    return 0 if res["status"] in ("complete", "insufficient_data") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
