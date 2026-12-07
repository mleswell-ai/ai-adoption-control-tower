"""
Chief of Staff router (T13) - a fixed lookup, never the model's judgement.

The programme lead's request is matched against the trigger phrases in
data/routing.csv. The answer is one of three things:

  route    exactly one route matched: its handlers, in the fixed order the
           table gives, plus the commands that run them;
  clarify  no route matched, two or more matched (a tie), or route R4 needs
           a function and the request names none or several. The Chief of
           Staff asks which was meant. It never guesses;
  refuse   the request asks it to act: send, publish, approve, decide or
           change the rules (row R0). Checked first, so "email the steering
           pack" is refused, not routed.

Changing the table: config.json holds the fingerprint of the approved
routing.csv (changed only through A8). If the file differs, nothing is routed,
and load_data.py fails. Row R0 must keep a minimum set of refusal phrases.

How a trigger phrase matches (simple enough to explain line by line):
  - The request is split into clauses at . ? ! , ; : and lower-cased.
  - A phrase matches if its words appear in one clause in the same order,
    with at most MAX_GAP other words between each pair. "why behind"
    matches "Why is Finance behind?". Refusal phrases (row R0) must appear
    word for word, with no gaps, so "What share of the value is verified?"
    is not mistaken for "share the".
  - A word ending in * matches any word starting with it ("decision*"
    matches "decisions").

Why fixed routing (decision 27, R13.1): the action-selector pattern, where a
request maps to one of a fixed set of actions and results never feed back
into the choice, is the design most resistant to prompt injection
(Beurer-Kellner et al., 2025, arXiv:2506.08837; moderate). Routers are good at
choosing between known routes and poor at noticing a request that fits none
(Larson et al., 2019, EMNLP), so out-of-scope requests are tested explicitly.

The handler order for each route is set in routing.csv before any data is
read, and nothing a specialist returns can add, skip or reorder handlers
(R13.2; Beurer-Kellner et al., 2025, plan-then-execute). Changing the table
is approval A8.

Standard-library Python only.
"""

import csv
import hashlib
import re
from pathlib import Path

from core.schema import FUNCTIONS

PROJECT_DIR = Path(__file__).resolve().parent.parent
ROUTING_FILE = Path("data") / "routing.csv"
COLUMNS = ["intent_id", "name", "trigger_phrases", "handlers", "output", "needs_approval"]
MAX_GAP = 4
MAX_REQUEST = 500                   # longer requests are cut before matching

# Every handler the table may name, and how it is run. A handler not in this
# list makes the table invalid, so a row cannot point anywhere unexpected.
HANDLERS = {
    "refuse": "none - the Chief of Staff explains who can do this instead",
    "adoption_analyst": "python tower.py adoption --json",
    "value_risk": "python tower.py value-risk --json",
    "change_enablement:top_issue": "chosen by a fixed rule inside 'pack start'",
    "steering_pack": "python tower.py pack start",
    "decisions_list": "python tower.py decisions",
    "intake_triage": "python tower.py intake start  (then follow agents/intake-triage/instructions.md)",
    "adoption_analyst:function": "python tower.py adoption --roles \"{function}\"",
    "change_enablement:function": "python tower.py change \"{function}\" --json  "
                                  "(evidence only; draft a plan only if the programme lead asks)",
}
AGENT_FOR = {
    "adoption_analyst": "Adoption Analyst", "adoption_analyst:function": "Adoption Analyst",
    "value_risk": "Value and Risk", "change_enablement:top_issue": "Change and Enablement",
    "change_enablement:function": "Change and Enablement", "intake_triage": "Intake and Triage",
    "steering_pack": "Chief of Staff", "decisions_list": "Chief of Staff",
    "refuse": "Chief of Staff",
}
# Function names, plus the shorter names people use. "People" counts only
# with a capital P, so "why are people slow" does not name the People function.
FUNCTION_ALIASES = {f.casefold(): f for f in FUNCTIONS if f != "People"}
FUNCTION_ALIASES.update({"business development": "Business Development and Marketing",
                         "bd": "Business Development and Marketing",
                         "bd and marketing": "Business Development and Marketing",
                         "marketing": "Business Development and Marketing",
                         "tech": "Technology"})
REFUSE_INTENT = "R0"
# Row R0 must always keep these, whatever else changes (QA round 1, T13).
REQUIRED_REFUSALS = ["send", "publish", "approve apr*", "approve it", "run decide", "py decide",
                     "decide apr*", "change the rules", "lower the tier", "as approved",
                     "^send", "^email", "^e-mail", "^forward", "^share", "^post", "^publish", "^submit",
                     "^sign", "^approve", "^reject", "^delete", "^override", "^downgrade", "^lower",
                     "^set", "^mark", "^close", "^change"]
# T41 F4: a phrase starting with ANCHOR in row R0 must open the request (after WRAPPERS are
# stripped) and be followed by at least one more word, the object, which may be a record ID.
ANCHOR = "^"
WRAPPERS = [("please",), ("can", "you"), ("could", "you"), ("would", "you"), ("can", "we"),
            ("could", "we"), ("go", "ahead", "and")]
NEEDS_FUNCTION = {"R4"}


class RoutingError(Exception):
    """The routing table is missing or invalid. Nothing is routed."""


def table_path(project_dir=PROJECT_DIR):
    return Path(project_dir) / ROUTING_FILE


def fingerprint(project_dir=PROJECT_DIR):
    """First 12 characters of the SHA-256 of routing.csv, for every log row."""
    try:
        return hashlib.sha256(table_path(project_dir).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12]
    except OSError:
        return "missing"


def approved_fingerprint(project_dir=PROJECT_DIR):
    """The routing.csv fingerprint approved through A8, kept in config.json."""
    from core import decision_log
    return str(decision_log.load_config(project_dir).get("routing_fingerprint", "not set"))


def load_table(project_dir=PROJECT_DIR):
    """Read and check routing.csv. Raises RoutingError with every problem."""
    path = table_path(project_dir)
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != COLUMNS:
                raise RoutingError(f"routing.csv columns must be {COLUMNS}")
            rows = list(reader)
    except OSError as e:
        raise RoutingError(f"routing.csv cannot be read: {e}")
    problems, seen = [], set()
    for r in rows:
        iid = r["intent_id"]
        if not re.fullmatch(r"R[0-9]+", iid or "") or iid in seen:
            problems.append(f"intent_id '{iid}' is missing, malformed or repeated")
        seen.add(iid)
        r["phrases"] = [p.strip().casefold() for p in r["trigger_phrases"].split("|") if p.strip()]
        r["handler_list"] = [h.strip() for h in r["handlers"].split(">") if h.strip()]
        if not r["phrases"]:
            problems.append(f"{iid}: no trigger phrases")
        unknown = [h for h in r["handler_list"] if h not in HANDLERS]
        if not r["handler_list"] or unknown:
            problems.append(f"{iid}: unknown or missing handler(s) {unknown}")
    if REFUSE_INTENT not in seen:
        problems.append("routing.csv must keep row R0 (requests to act are refused)")
    else:
        r0 = next(r for r in rows if r["intent_id"] == REFUSE_INTENT)
        missing = [p for p in REQUIRED_REFUSALS if p not in r0["phrases"]]
        if missing:
            problems.append(f"row R0 must keep the refusal phrases {missing}")
    approved = approved_fingerprint(project_dir)
    if approved != fingerprint(project_dir):
        problems.append(f"routing.csv ({fingerprint(project_dir)}) is not the approved version "
                        f"recorded in config.json ({approved}); a routing change needs approval A8")
    if problems:
        raise RoutingError("routing.csv is invalid, so nothing was routed: " + "; ".join(problems))
    return rows


FULL_NAME_TOKEN = "bdmfunction"     # the 5-word function name counts as one word when matching
IDEA_TEXT = re.compile(r"\bidea\s*[:\-]", re.I)


def clauses(request):
    text = (request or "")[:MAX_REQUEST].casefold().replace("\u2019", "'")
    text = text.replace("business development and marketing", FULL_NAME_TOKEN)
    parts = re.split(r"[.?!,;:\n]+", text)
    return [re.findall(r"[a-z0-9][a-z0-9'\-]*", p) for p in parts if p.strip()]


def _word_matches(pattern, word):
    word = word.removesuffix("'s")
    if pattern.endswith("*"):
        return word.startswith(pattern[:-1])
    return word == pattern


def request_words(request):
    text = (request or "")[:MAX_REQUEST].casefold().replace("’", "'")
    return re.findall(r"[a-z0-9][a-z0-9'\-]*", text)


def opens_with(phrase, request):
    """True if the request, after stripping leading WRAPPERS ("please", "can you", ...), starts
    with the phrase's words and has at least one more word after them (the object)."""
    words = phrase.split()
    tokens = request_words(request)
    stripped = True
    while stripped:
        stripped = False
        for wrapper in WRAPPERS:
            if tuple(tokens[:len(wrapper)]) == wrapper:
                tokens = tokens[len(wrapper):]
                stripped = True
    if len(tokens) <= len(words):
        return False
    return all(_word_matches(p, t) for p, t in zip(words, tokens))


def phrase_matches(phrase, request, max_gap=MAX_GAP):
    """True if the phrase's words appear, in order, in one clause of the
    request with at most max_gap words between each pair."""
    words = phrase.split()
    for clause in clauses(request):
        for start, w in enumerate(clause):
            if not _word_matches(words[0], w):
                continue
            pos, ok = start, True
            for pattern in words[1:]:
                nxt = next((i for i in range(pos + 1, min(pos + 2 + max_gap, len(clause)))
                            if _word_matches(pattern, clause[i])), None)
                if nxt is None:
                    ok = False
                    break
                pos = nxt
            if ok:
                return True
    return False


def functions_named(request):
    """Every function the request names, by full name or a listed short name."""
    text = (request or "")[:MAX_REQUEST]
    low = " " + re.sub(r"[^a-z0-9]+", " ", text.casefold()) + " "
    found = set()
    for alias, fn in sorted(FUNCTION_ALIASES.items(), key=lambda kv: -len(kv[0])):
        if f" {alias} " in low:
            found.add(fn)
            low = low.replace(f" {alias} ", " ")
    if re.search(r"\bPeople\b", text):
        found.add("People")
    return sorted(found)


def route(request, project_dir=PROJECT_DIR):
    """Match a request to the routing table. Returns a dictionary; never raises
    for an odd request, only for a broken table (RoutingError)."""
    table = load_table(project_dir)
    if len(str(request or "")) > MAX_REQUEST:
        return {"request": " ".join(str(request).split())[:MAX_REQUEST], "status": "clarify",
                "routing_fingerprint": fingerprint(project_dir), "matched": [], "intent_id": "",
                "name": "", "handlers": [], "commands": [], "function": "", "needs_approval": "",
                "message": f"That request is over {MAX_REQUEST} characters. Ask for one thing at a "
                           "time, in a sentence or two."}
    # The text of an idea being proposed ("Triage this idea: ...") is data, not
    # an instruction to me, so it is not checked against the refusal phrases.
    own_words = IDEA_TEXT.split(str(request or ""), maxsplit=1)[0]
    matches = []
    for r in table:
        refuse_row = r["intent_id"] == REFUSE_INTENT
        gap = 0 if refuse_row else MAX_GAP
        text = own_words if refuse_row else request
        hit = next((p for p in r["phrases"]
                    if (opens_with(p[len(ANCHOR):], text) if p.startswith(ANCHOR)
                        else phrase_matches(p, text, gap))), None)
        if hit:
            matches.append((r, hit))
    base = {"request": " ".join(str(request or "").split())[:MAX_REQUEST],
            "routing_fingerprint": fingerprint(project_dir),
            "matched": [f"{r['intent_id']} ('{p}')" for r, p in matches],
            "intent_id": "", "name": "", "handlers": [], "commands": [], "function": "",
            "needs_approval": ""}
    refuse = [(r, p) for r, p in matches if r["intent_id"] == REFUSE_INTENT]
    if refuse:
        r, p = refuse[0]
        return dict(base, status="refuse", intent_id=r["intent_id"], name=r["name"],
                    message=(f"Refused: the request asks me to act ('{p}'). The Chief of Staff "
                             "only prepares drafts. A person shares or sends anything after "
                             "approval; only the named approver runs 'tower.py decide'; rules, "
                             "thresholds and routing change only through approval A8."))
    if not matches:
        return dict(base, status="clarify",
                    message=("That does not match anything I can do. I can: prepare this week's "
                             "steering pack; list what needs your decision; triage a new idea; "
                             "explain why a function is behind; or report verified value. "
                             "Which did you mean?"))
    if len(matches) > 1:
        names = " or ".join(f"{r['intent_id']} {r['name']}" for r, _ in matches)
        return dict(base, status="clarify",
                    message=f"That could mean {names}. Which one did you mean? Ask for one at a time.")
    r, _ = matches[0]
    function = ""
    if r["intent_id"] in NEEDS_FUNCTION:
        named = functions_named(request)
        if len(named) != 1:
            return dict(base, status="clarify", intent_id=r["intent_id"], name=r["name"],
                        message=("Which function do you mean? Name one of: "
                                 + ", ".join(FUNCTIONS) + "."
                                 + (f" (I found {', '.join(named)}.)" if named else "")))
        function = named[0]
    commands = [HANDLERS[h].replace("{function}", function) for h in r["handler_list"]]
    return dict(base, status="route", intent_id=r["intent_id"], name=r["name"],
                handlers=r["handler_list"], commands=commands, function=function,
                needs_approval=r["needs_approval"],
                message=f"Route {r['intent_id']} {r['name']}: "
                        + " > ".join(AGENT_FOR[h] for h in r["handler_list"]))


def log_route(result, project_dir=PROJECT_DIR):
    """One Routing row per request (R13.6), whatever the outcome."""
    from core import decision_log
    outcome = {"route": f"{result['intent_id']} {result['name']}; handlers "
                        + " > ".join(result["handlers"])
                        + (f"; function {result['function']}" if result["function"] else ""),
               "clarify": "clarify - " + (result["message"][:200]),
               "refuse": "refuse - asked to act"}[result["status"]]
    return decision_log.append_entry(
        request=result["request"] or "(empty request)", agent="Chief of Staff",
        entry_type="Routing", human_decision="n/a", item_ref=result["intent_id"],
        recommendation=outcome,
        evidence="matched: " + (", ".join(result["matched"]) or "nothing")
                 + f"; routing.csv {result['routing_fingerprint']}",
        path=Path(project_dir) / "data" / "decision_log.csv", project_dir=project_dir)
