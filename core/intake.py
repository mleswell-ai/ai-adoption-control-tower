"""
Intake: collecting and checking an idea's answers before triage (T09).

The Intake and Triage agent (Claude) holds the conversation. This module does
the parts that must not depend on the model:
  - the fixed list of questions, in a fixed order, taken from rules.json;
  - starting a draft (pre-filled from the backlog for an existing idea);
  - checking each answer against the allowed values as it is given;
  - the "check your answers" summary the proposer confirms before triage.

The draft never shows a tier. The tier is worked out only after the proposer
confirms, by core/triage.py, so answers cannot be adjusted to steer the tier
before they are confirmed.

Evidence for the conversation design (cited in INTAKE-TRIAGE.md):
  - one question at a time: GDS, GOV.UK Design System, "Question pages";
  - check answers before submitting: GDS, GOV.UK Design System, "Check answers".

Drafts are JSON files in intake/drafts/. Standard-library Python only.
"""

import hashlib
import json
import os
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from core.schema import FUNCTIONS, ROLE_LEVELS
from core.store import read_rows
from core.triage import TriageError, _all_true, _clause_true, check_idea

PROJECT_DIR = Path(__file__).resolve().parent.parent

# Questions asked before the rules' own questions (they describe the idea and
# who proposed it, for the backlog). Wording is plain English on purpose.
IDEA_FIELDS = {
    "title": {"type": "text", "question": "What is a short name for the idea?"},
    "description": {"type": "text",
                    "question": "In one or two sentences, what would it do and for whom?"},
    "proposer_name": {"type": "text",
                      "question": "What is your name? (Demo data only: use a fictional name.)"},
    "proposer_role": {"type": "choice", "allowed": ROLE_LEVELS,
                      "question": "What is your role level?"},
}

# Plain-English labels for coded answers, so the proposer never sees a code.
LABELS = {
    "regulated_output": {"none": "No", "legal_advice": "Legal advice",
                         "audit_assurance": "Audit or assurance work",
                         "tax_advice": "Tax advice or returns", "Unknown": "Not sure"},
    "vendor_status": {"approved_platform": "The firm's approved platform",
                      "assessed_supplier": "A supplier that has passed the firm's assessment",
                      "unassessed": "A supplier not yet assessed",
                      "consumer": "A consumer or free tool", "Unknown": "Not sure"},
    "autonomy": {"content_only": "Only produces content",
                 "approve_each": "Suggests actions a person approves one by one",
                 "bounded": "Acts by itself within tight, reversible limits",
                 "open": "Acts in ways that are hard to reverse", "Unknown": "Not sure"},
    "scale": {"team": "One team", "function": "A whole function",
              "firmwide": "Across the firm", "Unknown": "Not sure"},
    "_yn": {"Y": "Yes", "N": "No", "Unknown": "Not sure", "Not applicable": "Not applicable"},
}

BACKLOG_TO_ANSWERS = ["function", "title", "description", "data_types", "client_data",
                      "personal_data", "special_category", "automated_decision",
                      "external_publication", "vendor", "human_review",
                      "proposer_name", "proposer_role"]


class IntakeError(ValueError):
    """Raised when a draft or an answer is not valid."""


def question_list(rules):
    """Every question in the order the agent asks them: the idea fields, then
    each rule input in rules.json order. Returns a list of dicts."""
    out = []
    for name, spec in IDEA_FIELDS.items():
        out.append({"field": name, **spec})
    for name, spec in rules["inputs"].items():
        if name in ("idea_id", "title"):
            continue
        out.append({"field": name, "type": spec["type"], "question": spec["question"],
                    "allowed": spec.get("allowed")})
    return out


def label(field, value):
    """How an answer is shown to the proposer."""
    if isinstance(value, list):
        return ", ".join(value) if value else "(none)"
    if value in (None, ""):
        return "(not answered yet)"
    table = LABELS.get(field) or LABELS["_yn"]
    return table.get(value, value)


# ---------------------------------------------------------------------------
# Drafts
# ---------------------------------------------------------------------------

def drafts_dir(project_dir=PROJECT_DIR):
    d = Path(project_dir) / "intake" / "drafts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def start_draft(rules, idea_id=None, project_dir=PROJECT_DIR):
    """Create a draft and return its path. For a backlog idea, the answers the
    backlog already holds are pre-filled (the proposer still confirms them),
    and vendor_status is pre-filled from the vendor name where rules.json
    knows it. Every other answer starts empty."""
    answers = {q["field"]: None for q in question_list(rules)}
    prefilled = []
    if idea_id:
        if not re.fullmatch(r"IDEA-[0-9]{4}", idea_id):
            raise IntakeError("An idea ID looks like IDEA-0014.")
        rows = read_rows(Path(project_dir) / "data" / "use_case_backlog.csv")
        row = next((r for r in rows if r["idea_id"] == idea_id), None)
        if row is None:
            raise IntakeError(f"{idea_id} is not in use_case_backlog.csv.")
        for f in BACKLOG_TO_ANSWERS:
            value = row[f]
            answers[f] = [v.strip() for v in value.split(";") if v.strip()] if f == "data_types" else value
            prefilled.append(f)
        status = rules.get("vendor_lookup", {}).get(row["vendor"])
        answers["vendor_status"] = status or "unassessed"
        prefilled.append("vendor_status")
        name = idea_id
    else:
        name = "NEW-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    draft = {"idea_id": idea_id or "", "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "prefilled_from_backlog": prefilled, "answers": answers}
    path = drafts_dir(project_dir) / f"{name}.json"
    n = 2
    while not idea_id and path.exists():          # two new drafts in the same second
        path = drafts_dir(project_dir) / f"{name}-{n}.json"
        n += 1
    if path.exists():
        raise IntakeError(f"A draft already exists: {path.name}. Carry on with it, or "
                          "delete it in your file explorer to start again.")
    save_draft(path, draft)
    return path


def load_draft(path):
    try:
        with open(path, encoding="utf-8") as f:
            draft = json.load(f)
    except FileNotFoundError:
        raise IntakeError(f"Draft not found: {path}")
    except json.JSONDecodeError as e:
        raise IntakeError(f"Draft is not valid JSON: {e}")
    if not isinstance(draft, dict) or not isinstance(draft.get("answers"), dict):
        raise IntakeError("Draft is not in the expected format.")
    return draft


def save_draft(path, draft):
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(draft, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def normalise(text):
    """Text for comparison: Unicode NFKC, invisible format characters (such as
    zero-width spaces) removed, case and extra spaces ignored."""
    text = unicodedata.normalize("NFKC", str(text or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return " ".join(text.split()).casefold()


def title_key(text):
    """A title for duplicate checks: normalised, with punctuation removed."""
    return " ".join(re.sub(r"[^\w\s]", " ", normalise(text)).split())


def same_person(a, b):
    """Names match ignoring case, spacing and invisible characters."""
    return normalise(a) == normalise(b)


def parse_answer(rules, field, raw):
    """Check one answer and return the value to store. Raises IntakeError
    with the allowed values if it is not valid. Nothing is guessed."""
    specs = {q["field"]: q for q in question_list(rules)}
    if field not in specs:
        raise IntakeError(f"'{field}' is not an intake question. "
                          f"Questions: {', '.join(specs)}")
    spec = specs[field]
    text = " ".join(str(raw).split())
    if not text:
        raise IntakeError(f"'{field}' needs an answer. Use 'Unknown' if the proposer is not sure.")
    if spec["type"] == "list":
        values = [v.strip() for v in text.split(";") if v.strip()]
        bad = [v for v in values if v not in spec["allowed"]]
        if bad or not values:
            raise IntakeError(f"{field}: {bad or text} not allowed. Choose from "
                              f"{spec['allowed']}, separated by '; '.")
        return sorted(set(values))
    if spec["type"] == "choice":
        if text not in spec["allowed"]:
            raise IntakeError(f"{field}: '{text}' not allowed. Choose one of {spec['allowed']}.")
        return text
    if len(text) > 1000:
        raise IntakeError(f"{field}: keep it under 1,000 characters.")
    return text


def set_answer(path, rules, field, raw):
    folder = Path(path).resolve().parent
    if (folder.name, folder.parent.name) != ("drafts", "intake"):
        raise IntakeError("Answers can only be changed in a draft in intake/drafts; "
                          "a submitted draft is a record and stays as it was.")
    draft = load_draft(path)
    draft["answers"][field] = parse_answer(rules, field, raw)
    draft["prefilled_from_backlog"] = [f for f in draft.get("prefilled_from_backlog", []) if f != field]
    draft.pop("summary_shown_for", None)          # any change means the summary is shown again
    draft.pop("summary_shown_at", None)
    save_draft(path, draft)
    return draft


def problems(rules, answers):
    """Everything that stops triage: missing answers, invalid values and
    answers that contradict each other. Returns a list (empty if ready)."""
    out = []
    for q in question_list(rules):
        value = answers.get(q["field"])
        if value in (None, "", []):
            out.append(f"'{q['field']}' is not answered yet")
            continue
        # Re-check every answer, in case the draft file was edited by hand.
        raw = "; ".join(value) if isinstance(value, list) else value
        if not isinstance(raw, str):
            out.append(f"'{q['field']}' must be text")
            continue
        try:
            if parse_answer(rules, q["field"], raw) != value:
                out.append(f"'{q['field']}' was not recorded through 'intake set'")
        except IntakeError as e:
            out.append(str(e))
    extra = set(answers) - {q["field"] for q in question_list(rules)}
    if extra:
        out.append(f"unexpected answers in the draft: {sorted(extra)}")
    if out:
        return out
    for f in ("function",):
        if answers[f] not in FUNCTIONS:
            out.append(f"function '{answers[f]}' is not one of the 8 functions")
    try:
        facts = check_idea(answers, rules)
    except TriageError as e:
        return out + [str(e)]
    for name, d in rules["derived"].items():
        facts[name] = any(_clause_true(c, facts) for c in d["any"])
    for k in rules.get("consistency_checks", []):
        if _all_true(k["when"], facts):
            out.append(k["error"])
    return out


def answers_fingerprint(answers):
    """SHA-256 of the answers, so triage can tell whether the summary the
    proposer confirmed is the one for these exact answers."""
    text = json.dumps(answers, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def mark_summary_shown(path, rules):
    """Record that the summary was shown for the current answers. triage
    refuses unless this matches, so the summary cannot be skipped and any
    later change to an answer needs the summary shown again."""
    draft = load_draft(path)
    if problems(rules, draft["answers"]):
        return draft
    draft["summary_shown_for"] = answers_fingerprint(draft["answers"])
    draft["summary_shown_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    save_draft(path, draft)
    return draft


def summary(rules, draft):
    """The 'check your answers' text, one line per question, with no tier."""
    lines = []
    pre = set(draft.get("prefilled_from_backlog", []))
    for n, q in enumerate(question_list(rules), start=1):
        value = draft["answers"].get(q["field"])
        mark = "  (from the backlog - please confirm)" if q["field"] in pre else ""
        lines.append(f"{n:>2}. {q['question']}\n    Answer: {label(q['field'], value)}{mark}")
    return "\n".join(lines)
